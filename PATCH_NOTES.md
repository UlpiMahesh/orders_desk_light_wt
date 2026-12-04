# Orders Desk update

## Order workbook sequence
- Standard markets: stores follow the left-to-right store order in the source workbook.
- Dallas workbook: stores follow DALLAS, PARIS, then LUFKIN tab order, and the store-column order within each tab.
- Houston workbook: stores follow the configured six-dealer sheet order and the store-column order within each dealer sheet.
- For each store, Overnight is output before Ground. SKUs remain alphabetical within each store/shipping group.

## Houston handling
- Kept the existing six-dealer Houston converter and its Aqeel/Houston mapping.
- Kept full allocation validation against Allocation column C (Actual Allocation).
- No change to the existing Houston aliases, pack handling, or Checks worksheet.

## Result-file access
- History now lists output files saved with each run and provides direct Open and Folder actions.
- The History page's View all files action navigates to Files & Results.
- Result workbooks in run folders are classified as Results, including result workbook names other than the original exact prefix.

## Validation
- Python source compilation passed.
- `tests/test_core.py`: 14 passed.
- Full GUI test collection could not run in this Linux validation environment because PySide6 is not installed here; run the full test suite in the project's Windows virtual environment.
