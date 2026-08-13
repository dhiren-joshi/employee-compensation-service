"""Employee Compensation Service.

HTTP-triggered Azure Functions over an Azure SQL database. Clients call these
endpoints; nothing talks to the database directly.
"""

import json
import logging
from datetime import date
from decimal import Decimal

import azure.functions as func
import pyodbc

from db import run_query

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)

# Part C option: default bonus rate for employees who don't have one.
# This is a business rule, not a secret, so it lives in the code.
DEFAULT_BONUS_RATE = 0.05


# ---------- helpers ----------

def _serialise(value):
    """json.dumps can't handle Decimal or date, so convert them here."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"Cannot serialise {type(value)}")


def json_response(data, status=200):
    return func.HttpResponse(
        json.dumps(data, default=_serialise),
        status_code=status,
        mimetype="application/json",
    )


def error_response(message, status):
    return json_response({"error": message}, status)


def get_employee_id(req):
    """Read the employee ID from the route, or None if it isn't a number."""
    try:
        return int(req.route_params.get("employeeId"))
    except (TypeError, ValueError):
        return None


# ==========================================================================
# Part A - CRUD
# ==========================================================================

@app.route(route="employees", methods=["POST"])
def create_employee(req: func.HttpRequest) -> func.HttpResponse:
    """Create an employee. Bonus is optional."""
    try:
        body = req.get_json()
    except ValueError:
        return error_response("Request body must be valid JSON", 400)

    first_name = body.get("firstName")
    last_name = body.get("lastName")
    salary = body.get("salary")
    department_id = body.get("departmentId")

    if not first_name or not last_name:
        return error_response("firstName and lastName are required", 400)
    if salary is None or department_id is None:
        return error_response("salary and departmentId are required", 400)

    try:
        salary = Decimal(str(salary))
    except Exception:
        return error_response("salary must be a number", 400)
    if salary < 0:
        return error_response("salary cannot be negative", 400)

    # Missing bonus stays NULL - that is what "no bonus awarded" means.
    bonus = body.get("bonus")
    if bonus is not None:
        try:
            bonus = Decimal(str(bonus))
        except Exception:
            return error_response("bonus must be a number", 400)
        if bonus < 0:
            return error_response("bonus cannot be negative", 400)

    try:
        result = run_query(
            """
            INSERT INTO dbo.Employee
                (FirstName, LastName, DepartmentID, Salary, Bonus, HireDate)
            OUTPUT INSERTED.EmployeeID
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (first_name, last_name, department_id, salary, bonus, body.get("hireDate")),
            fetch="one",
        )
        return json_response({"employeeId": result["EmployeeID"]}, 201)

    except pyodbc.IntegrityError:
        return error_response(f"Department {department_id} does not exist", 400)
    except pyodbc.Error as exc:
        logging.error("Database error creating employee: %s", exc)
        return error_response("Database error", 500)


@app.route(route="employees/{employeeId}", methods=["GET"])
def get_employee(req: func.HttpRequest) -> func.HttpResponse:
    """Get one employee by ID."""
    employee_id = get_employee_id(req)
    if employee_id is None:
        return error_response("employeeId must be a number", 400)

    try:
        employee = run_query(
            """
            SELECT e.EmployeeID, e.FirstName, e.LastName, e.DepartmentID,
                   d.DepartmentName, e.Salary, e.Bonus, e.HireDate
            FROM dbo.Employee e
            JOIN dbo.Department d ON d.DepartmentID = e.DepartmentID
            WHERE e.EmployeeID = ?
            """,
            (employee_id,),
            fetch="one",
        )
        if employee is None:
            return error_response(f"Employee {employee_id} not found", 404)
        return json_response(employee)

    except pyodbc.Error as exc:
        logging.error("Database error reading employee: %s", exc)
        return error_response("Database error", 500)


@app.route(route="employees", methods=["GET"])
def list_employees(req: func.HttpRequest) -> func.HttpResponse:
    """List employees, optionally filtered by department.

    Pass ?applyDefaultBonus=true to see the Part C default bonus applied.
    """
    department_id = req.params.get("departmentId")
    apply_default = req.params.get("applyDefaultBonus", "").lower() == "true"

    if apply_default:
        # Part C: calculated at read time, not stored. See README.
        bonus_column = """
            CASE WHEN e.Bonus IS NULL THEN ROUND(e.Salary * ?, 2)
                 ELSE e.Bonus END AS EffectiveBonus"""
        params = [DEFAULT_BONUS_RATE]
    else:
        bonus_column = " e.Bonus"
        params = []

    sql = f"""
        SELECT e.EmployeeID, e.FirstName, e.LastName, e.DepartmentID,
               d.DepartmentName, e.Salary,{bonus_column}, e.HireDate
        FROM dbo.Employee e
        JOIN dbo.Department d ON d.DepartmentID = e.DepartmentID
    """

    if department_id:
        try:
            params.append(int(department_id))
        except ValueError:
            return error_response("departmentId must be a number", 400)
        sql += " WHERE e.DepartmentID = ?"

    sql += " ORDER BY e.EmployeeID"

    try:
        employees = run_query(sql, tuple(params))
        return json_response({"count": len(employees), "employees": employees})
    except pyodbc.Error as exc:
        logging.error("Database error listing employees: %s", exc)
        return error_response("Database error", 500)


@app.route(route="employees/{employeeId}", methods=["PUT"])
def update_employee(req: func.HttpRequest) -> func.HttpResponse:
    """Update an employee, for example to change their bonus.

    Only the fields sent in the body are changed.
    """
    employee_id = get_employee_id(req)
    if employee_id is None:
        return error_response("employeeId must be a number", 400)

    try:
        body = req.get_json()
    except ValueError:
        return error_response("Request body must be valid JSON", 400)

    allowed = {
        "firstName": "FirstName",
        "lastName": "LastName",
        "departmentId": "DepartmentID",
        "salary": "Salary",
        "bonus": "Bonus",
        "hireDate": "HireDate",
    }

    updates = []
    params = []
    for field, value in body.items():
        if field not in allowed:
            return error_response(f"Unknown field: {field}", 400)
        # Column names come from the dictionary above, never from the request,
        # and every value is passed as a parameter.
        updates.append(f"{allowed[field]} = ?")
        params.append(value)

    if not updates:
        return error_response("No fields to update", 400)

    params.append(employee_id)

    try:
        rows_affected = run_query(
            f"UPDATE dbo.Employee SET {', '.join(updates)} WHERE EmployeeID = ?",
            tuple(params),
            fetch="none",
        )
        if rows_affected == 0:
            return error_response(f"Employee {employee_id} not found", 404)
        return json_response({"employeeId": employee_id, "updated": list(body.keys())})

    except pyodbc.IntegrityError:
        return error_response("Invalid value - check departmentId exists", 400)
    except pyodbc.Error as exc:
        logging.error("Database error updating employee: %s", exc)
        return error_response("Database error", 500)


@app.route(route="employees/{employeeId}", methods=["DELETE"])
def delete_employee(req: func.HttpRequest) -> func.HttpResponse:
    """Delete an employee."""
    employee_id = get_employee_id(req)
    if employee_id is None:
        return error_response("employeeId must be a number", 400)

    try:
        rows_affected = run_query(
            "DELETE FROM dbo.Employee WHERE EmployeeID = ?",
            (employee_id,),
            fetch="none",
        )
        if rows_affected == 0:
            return error_response(f"Employee {employee_id} not found", 404)
        return json_response({"message": f"Employee {employee_id} deleted"})

    except pyodbc.Error as exc:
        logging.error("Database error deleting employee: %s", exc)
        return error_response("Database error", 500)


# ==========================================================================
# Part B - compensation reports
# ==========================================================================

@app.route(route="reports/total-bonus", methods=["GET"])
def total_bonus(req: func.HttpRequest) -> func.HttpResponse:
    """1. Total bonus for the company, treating no bonus as 0."""
    try:
        result = run_query(
            """
            SELECT COALESCE(SUM(COALESCE(Bonus, 0)), 0) AS TotalBonus,
                   COUNT(*)     AS EmployeeCount,
                   COUNT(Bonus) AS EmployeesWithBonus
            FROM dbo.Employee
            """,
            fetch="one",
        )
        return json_response(result)
    except pyodbc.Error as exc:
        logging.error("Database error in total bonus report: %s", exc)
        return error_response("Database error", 500)


@app.route(route="reports/no-bonus", methods=["GET"])
def employees_without_bonus(req: func.HttpRequest) -> func.HttpResponse:
    """2. Employees who have never received a bonus."""
    try:
        employees = run_query(
            """
            SELECT e.EmployeeID, e.FirstName, e.LastName, e.Salary,
                   e.HireDate, d.DepartmentName
            FROM dbo.Employee e
            JOIN dbo.Department d ON d.DepartmentID = e.DepartmentID
            WHERE e.Bonus IS NULL
            ORDER BY e.LastName
            """
        )
        return json_response({"count": len(employees), "employees": employees})
    except pyodbc.Error as exc:
        logging.error("Database error in no-bonus report: %s", exc)
        return error_response("Database error", 500)


@app.route(route="reports/bonus-percentage", methods=["GET"])
def bonus_percentage(req: func.HttpRequest) -> func.HttpResponse:
    """3. Bonus as a percentage of salary, to 2 decimal places."""
    try:
        employees = run_query(
            """
            SELECT e.EmployeeID, e.FirstName, e.LastName, e.Salary, e.Bonus,
                   ROUND(e.Bonus * 100.0 / NULLIF(e.Salary, 0), 2) AS BonusPercent
            FROM dbo.Employee e
            WHERE e.Bonus IS NOT NULL
            ORDER BY BonusPercent DESC
            """
        )
        return json_response({"count": len(employees), "employees": employees})
    except pyodbc.Error as exc:
        logging.error("Database error in bonus percentage report: %s", exc)
        return error_response("Database error", 500)


@app.route(route="reports/departments-over-average", methods=["GET"])
def departments_over_average(req: func.HttpRequest) -> func.HttpResponse:
    """4. Departments where total bonus is more than the average salary."""
    try:
        departments = run_query(
            """
            SELECT d.DepartmentID, d.DepartmentName, d.Location,
                   COUNT(e.EmployeeID)       AS EmployeeCount,
                   SUM(COALESCE(e.Bonus, 0)) AS TotalBonus,
                   CAST(AVG(e.Salary) AS DECIMAL(12,2)) AS AverageSalary
            FROM dbo.Department d
            JOIN dbo.Employee e ON e.DepartmentID = d.DepartmentID
            GROUP BY d.DepartmentID, d.DepartmentName, d.Location
            HAVING SUM(COALESCE(e.Bonus, 0)) > AVG(e.Salary)
            ORDER BY TotalBonus DESC
            """
        )
        return json_response({"count": len(departments), "departments": departments})
    except pyodbc.Error as exc:
        logging.error("Database error in departments report: %s", exc)
        return error_response("Database error", 500)


@app.route(route="reports/bonus-ranking", methods=["GET"])
def bonus_ranking(req: func.HttpRequest) -> func.HttpResponse:
    """5. Employees ranked by bonus, with no-bonus employees ranked last."""
    try:
        employees = run_query(
            """
            SELECT e.EmployeeID, e.FirstName, e.LastName, e.Bonus,
                   RANK() OVER (
                       ORDER BY CASE WHEN e.Bonus IS NULL THEN 1 ELSE 0 END,
                                e.Bonus DESC
                   ) AS BonusRank
            FROM dbo.Employee e
            ORDER BY BonusRank, e.LastName
            """
        )
        return json_response({"count": len(employees), "employees": employees})
    except pyodbc.Error as exc:
        logging.error("Database error in bonus ranking report: %s", exc)
        return error_response("Database error", 500)


@app.route(route="reports/top-earner", methods=["GET"])
def top_earner(req: func.HttpRequest) -> func.HttpResponse:
    """6. Highest base salary, and whether that person also has the
    highest total compensation."""
    try:
        highest_salary = run_query(
            """
            SELECT TOP 1 EmployeeID, FirstName, LastName, Salary, Bonus,
                   Salary + COALESCE(Bonus, 0) AS TotalCompensation
            FROM dbo.Employee
            ORDER BY Salary DESC
            """,
            fetch="one",
        )
        highest_total = run_query(
            """
            SELECT TOP 1 EmployeeID, FirstName, LastName, Salary, Bonus,
                   Salary + COALESCE(Bonus, 0) AS TotalCompensation
            FROM dbo.Employee
            ORDER BY Salary + COALESCE(Bonus, 0) DESC
            """,
            fetch="one",
        )

        if highest_salary is None:
            return json_response({"message": "No employees found"})

        return json_response({
            "highestSalary": highest_salary,
            "highestTotalCompensation": highest_total,
            "sameEmployee": highest_salary["EmployeeID"] == highest_total["EmployeeID"],
        })

    except pyodbc.Error as exc:
        logging.error("Database error in top earner report: %s", exc)
        return error_response("Database error", 500)
