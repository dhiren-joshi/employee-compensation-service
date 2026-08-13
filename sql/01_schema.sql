-- Employee Compensation Service - table setup
-- Run this first, then 02_seed.sql
-- Target: Azure SQL Database

IF OBJECT_ID('dbo.Employee', 'U') IS NOT NULL DROP TABLE dbo.Employee;
IF OBJECT_ID('dbo.Department', 'U') IS NOT NULL DROP TABLE dbo.Department;
GO

CREATE TABLE dbo.Department (
    DepartmentID   INT          NOT NULL PRIMARY KEY,
    DepartmentName VARCHAR(100) NOT NULL,
    Location       VARCHAR(100) NULL
);
GO

CREATE TABLE dbo.Employee (
    EmployeeID   INT           IDENTITY(1,1) PRIMARY KEY,
    FirstName    VARCHAR(50)   NOT NULL,
    LastName     VARCHAR(50)   NOT NULL,
    DepartmentID INT           NOT NULL,
    Salary       DECIMAL(12,2) NOT NULL,
    Bonus        DECIMAL(12,2) NULL,      -- NULL = no bonus awarded
    HireDate     DATE          NULL,
    CONSTRAINT FK_Employee_Department
        FOREIGN KEY (DepartmentID) REFERENCES dbo.Department (DepartmentID)
);
GO

-- The list endpoint filters employees by department, so index that column.
CREATE INDEX IX_Employee_DepartmentID ON dbo.Employee (DepartmentID);
GO
