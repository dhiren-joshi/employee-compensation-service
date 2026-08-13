# Employee Compensation Service

A backend service for an HR team to manage employee and department records and answer
questions about staff bonuses. Built with HTTP-triggered Azure Functions (Python) over
an Azure SQL database. Clients call the endpoints; nothing connects to the database
directly.

## Files

```
function_app.py               all the HTTP endpoints
db.py                         connection handling
sql/01_schema.sql             creates the tables
sql/02_seed.sql               sample data
local.settings.json.example   config template
```

## Setup

**1. Create the database**

Create an Azure SQL database (I used the free serverless tier). Under Networking,
enable the public endpoint and add a firewall rule for your client IP.

**2. Create the tables**

Run `sql/01_schema.sql` then `sql/02_seed.sql`. The portal Query editor works fine.
Check it worked:

```sql
SELECT COUNT(*) FROM dbo.Employee;   -- 13
```

**3. Configure**

```bash
cp local.settings.json.example local.settings.json
```

Paste your ODBC connection string into `SQL_CONNECTION_STRING`. This file is gitignored.

**4. Run**

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
func start
```

Runs on `http://localhost:7071`.

Note: the serverless database pauses when idle, so the first request after a break can
take up to a minute while it wakes up. The connection timeout is set to 60 seconds to
allow for this.

## Endpoints

### Part A - data access

| Method | Route |
|---|---|
| POST | `/api/employees` |
| GET | `/api/employees/{id}` |
| GET | `/api/employees` (optional `?departmentId=`) |
| PUT | `/api/employees/{id}` |
| DELETE | `/api/employees/{id}` |

```bash
# create - no bonus
curl -X POST http://localhost:7071/api/employees \
  -H "Content-Type: application/json" \
  -d '{"firstName":"Asha","lastName":"Kamat","departmentId":1,"salary":900000,"hireDate":"2024-03-01"}'

# award a bonus later
curl -X PUT http://localhost:7071/api/employees/14 \
  -H "Content-Type: application/json" -d '{"bonus":75000}'

# filter by department
curl "http://localhost:7071/api/employees?departmentId=2"
```

### Part B - reports

| Route | Question |
|---|---|
| `/api/reports/total-bonus` | 1. Total bonus, no bonus counted as 0 |
| `/api/reports/no-bonus` | 2. Employees who never got a bonus |
| `/api/reports/bonus-percentage` | 3. Bonus as % of salary |
| `/api/reports/departments-over-average` | 4. Departments where total bonus > average salary |
| `/api/reports/bonus-ranking` | 5. Ranked by bonus, no-bonus last |
| `/api/reports/top-earner` | 6. Highest salary vs highest total compensation |

With the sample data: total bonus is 1,665,000 across 13 employees, 4 of whom have never
received one.

## Decisions

**NULL bonus is not the same as a bonus of zero.** The brief says NULL means no bonus,
so I kept them separate. Only report 1 collapses them, because it explicitly asks for
missing bonuses to count as 0. The sample data has one employee with a bonus of exactly
0.00 so the difference is visible.

**Ranking with no-bonus employees last.** SQL Server has no NULLS LAST, so I sorted on
a CASE expression first:

```sql
ORDER BY CASE WHEN Bonus IS NULL THEN 1 ELSE 0 END, Bonus DESC
```

I avoided `ORDER BY COALESCE(Bonus, 0) DESC` because it would tie someone who got
nothing with someone who was awarded zero.

**RANK, not ROW_NUMBER.** Two employees in the sample data have the same bonus.
ROW_NUMBER would put one above the other for no reason; RANK gives them both the same
position.

**The 5% default bonus is calculated on read, not written to the table.** This was the
optional part, and I chose read-time for three reasons:

- The Bonus column records what HR actually awarded. If I write 5% into it, I can no
  longer tell who was awarded nothing, and report 2 stops working.
- A stored value is wrong as soon as someone's salary changes, so it would need a
  recalculation job.
- It is a display rule that might change; the awarded amount is a fact that doesn't.

It's available as `?applyDefaultBonus=true` on the list endpoint, so the caller opts in.

**Secrets.** The connection string is read from an app setting. Locally that's
`local.settings.json`, which is gitignored; in Azure it goes in the Function App's
configuration.

**SQL injection.** All values are passed as parameters. The update endpoint builds its
SET clause dynamically, but the column names come from a fixed dictionary in the code,
so a client can't inject one.

**Error handling.** 400 for bad input, 404 when an employee doesn't exist, 500 for
database errors. Database errors are logged in full but the response only says
"Database error", since the real message can reveal the schema.

## Assumptions

1. A bonus of 0.00 counts as having received a bonus. Only NULL means never received one.
2. Every employee belongs to a department, so DepartmentID is NOT NULL.
3. Bonus percentage is against base salary, with NULLIF guarding against a zero salary.
4. Delete is a hard delete. A real HR system would probably soft-delete for audit
   purposes.
5. Report 6 returns a single top earner. If two people tied on salary, this would need
   changing to return both.

## If I had more time

- Tests against a local SQL Server container
- Soft delete with an audit trail
- Managed identity instead of a password in the connection string
