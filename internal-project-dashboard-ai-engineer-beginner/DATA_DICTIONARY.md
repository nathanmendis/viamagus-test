# Data dictionary

All figures in this pack are synthetic. They do not describe real people or real Viamagus work. Reporting questions that are "as of" a date use **31 October 2026** as the reporting date unless the question names another date.

Clean and reconcile the files in code. Do not edit the shipped files by hand.

## timesheets.csv

One row is a booked line of work. The grain is one row per employee, work date, and project.

If more than one row shares the same `employee_id`, `work_date` and `project_code`, those rows are a duplicate booking. Count that work once. Where values differ, keep the row with the earlier `entry_id`.

| Column | Meaning |
|---|---|
| `entry_id` | Unique identifier for the row. |
| `employee_id` | Worker identifier (for example E01). |
| `work_date` | The date the work was booked, as YYYY-MM-DD. |
| `project_code` | Project code used on the booking. A project may appear under more than one code; see `legacy_code` on `budgets.csv`. |
| `hours_value` | Quantity of time, in the unit given by `unit`. |
| `unit` | `hour` or `day`. A day is 8 hours. |
| `cost_inr` | Booked cost of this row, in Indian rupees. Use this column as the source for spend. Do not rebuild spend from hours unless you are checking consistency with the booked cost. |

For a question about a calendar window (for example October 2026), include rows whose `work_date` falls in that window. For a question that is as of a date, include rows whose `work_date` is on or before that date.

## milestones.csv

One row per baseline version of a milestone. A milestone may have more than one row if the plan was updated.

| Column | Meaning |
|---|---|
| `milestone_id` | Identifier for the milestone. The same id is used on every version of that milestone. |
| `version` | Baseline version number, starting at 1. Version 1 is the original plan. |
| `project_code` | Current project code. |
| `milestone_name` | Short name of the milestone. |
| `planned_date` | Planned finish date on this baseline, as YYYY-MM-DD. |
| `current_date` | Expected or actual finish date recorded on this row, as YYYY-MM-DD. |
| `status` | `planned`, `slipped`, or `done`. |

Slip in days is the latest `current_date` minus the original planned date (the `planned_date` on version 1). A later plan does not change the original planned date. A later current date is a positive slip.

## budgets.csv

One row per approved budget version for a project.

| Column | Meaning |
|---|---|
| `budget_id` | Unique identifier for the version. |
| `project_code` | Current project code. |
| `legacy_code` | Previous project code if the project was renamed; empty otherwise. Rows under either code belong to the same project. |
| `version` | Version number, starting at 1. |
| `effective_from` | First date this version is in force, as YYYY-MM-DD. |
| `approved_budget_inr` | Approved budget in Indian rupees. |

The approved budget as of a date is the version whose `effective_from` is the latest date on or before that date. A version that becomes effective after the date is not yet in force.

## tickets.csv

One row per ticket status event. A ticket may have several events over time.

| Column | Meaning |
|---|---|
| `event_id` | Unique identifier for the event. |
| `ticket_id` | Ticket identifier. |
| `project_code` | Project code. |
| `event_at` | When the status changed, as YYYY-MM-DDThh:mm:ss. |
| `status` | `opened`, `closed`, or `reopened`. A status of `reopened` means the ticket is open again. |

A ticket is open as of a date if its last event on or before that date has a status other than `closed`. Events after the date are ignored.

## Project codes

Current codes in the pack include HRB-2025, NMB-2025, KEL-2026, ATL-2024 and QIL-2026. Use `budgets.csv` to see whether a code has a `legacy_code`.
