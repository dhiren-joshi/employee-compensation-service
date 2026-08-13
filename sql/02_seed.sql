-- Sample data for testing the reports.
-- Run 01_schema.sql first.

DELETE FROM dbo.Employee;
DELETE FROM dbo.Department;
GO

INSERT INTO dbo.Department (DepartmentID, DepartmentName, Location) VALUES
    (1, 'Engineering',     'Pune'),
    (2, 'Sales',           'Mumbai'),
    (3, 'Human Resources', 'Bengaluru'),
    (4, 'Finance',         NULL);
GO

INSERT INTO dbo.Employee (FirstName, LastName, DepartmentID, Salary, Bonus, HireDate) VALUES
    ('Priya',  'Nair',     1, 2400000.00, NULL,      '2018-03-12'),
    ('Rahul',  'Deshmukh', 1, 2350000.00, 400000.00, '2019-07-01'),
    ('Aditya', 'Kulkarni', 1, 1200000.00, 150000.00, '2021-01-18'),
    ('Sneha',  'Iyer',     1, 1100000.00, NULL,      '2022-06-05'),
    ('Vikram', 'Rao',      1,  950000.00, 150000.00, '2023-02-20'),
    ('Meera',  'Joshi',    2,  700000.00, 300000.00, '2020-09-14'),
    ('Arjun',  'Pillai',   2,  600000.00, 250000.00, '2021-11-02'),
    ('Farhan', 'Shaikh',   2,  500000.00, 200000.00, '2023-08-21'),
    ('Kavya',  'Menon',    3,  800000.00,      0.00, '2019-04-30'),
    ('Deepak', 'Sharma',   3,  650000.00, NULL,      '2022-02-14'),
    ('Ananya', 'Ghosh',    4,  900000.00, 120000.00, '2020-01-06'),
    ('Rohit',  'Verma',    4,  850000.00, NULL,      '2024-05-13'),
    ('Nikhil', 'Bose',     4,  780000.00,  95000.00, '2021-10-11');
GO

-- Notes on the data:
--   Priya has the highest salary but no bonus, while Rahul has the highest
--   total compensation. This makes report 6 return an interesting answer.
--   Aditya and Vikram have the same bonus, so report 5 has a tie to rank.
--   Kavya has a bonus of 0.00, which is different from NULL.
--   Sales is the only department where total bonus beats average salary.
--
-- Expected results: total bonus 1,665,000 across 13 employees, 4 with no bonus.
