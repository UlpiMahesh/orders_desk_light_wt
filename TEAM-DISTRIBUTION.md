# Orders Desk — Team Distribution

## What you share with employees

Share the single release archive produced by the Windows build:

`OrdersDesk-Team-Release-<version>.zip`

It contains:
- `OrdersDesk-Setup-<version>.exe` — recommended installation.
- `OrdersDesk-Portable-<version>.zip` — optional portable copy.
- `TEAM-INSTALL.txt` — employee instructions.

Employees do not need Python, PyCharm, VS Code, Git, or a separate Playwright installation.

## Build the installer once

The installer must be built on Windows. This repository is prepared to build it through GitHub Actions.

1. Upload this project folder to a private company GitHub repository. Do not upload `.venv`, `.buildvenv`, `build`, `dist`, credentials, or employee data.
2. In GitHub, open **Actions**.
3. Select **Build Orders Desk Windows team release**.
4. Select **Run workflow** and run it from the intended release branch.
5. Wait for all steps to pass, including tests, PyInstaller, Chromium bundling and Inno Setup.
6. Open the successful workflow run and download the `OrdersDesk-Team-Release` artifact.
7. Extract that artifact. It contains the installer, portable ZIP and team instructions.
8. Distribute the extracted `OrdersDesk-Team-Release-<version>.zip` through the company's approved file-sharing location.

For a versioned release, update `src/orders_desk/__init__.py`, commit the change, and push a tag such as `v1.0.1`. The same workflow runs automatically for tags beginning with `v`.

## Employee installation

1. Download and extract `OrdersDesk-Team-Release-<version>.zip`.
2. Run `OrdersDesk-Setup-<version>.exe`.
3. Keep the default per-user install location.
4. Leave **Create a desktop shortcut** selected.
5. Finish installation and launch **Orders Desk** from the Desktop or Start Menu.
6. On first launch, configure the employee's own master files and workspace as prompted by the app.

The installer copies the complete PyInstaller one-folder application, including `_internal`. Do not copy `OrdersDesk.exe` by itself to the Desktop.

## Employee data

- Each employee uses their own `Documents\OrdersDesk` workspace.
- Each employee maintains their own master workbooks.
- Do not put portal passwords, `marketlogins*.xlsx`, `.env` files, or real order data into GitHub or the release archive.
- Uninstalling the program should not be used as a way to remove employee workspace data.

## Current scope and limitations

This is a desktop distribution package. It does not by itself provide cloud accounts, centralized market assignment, cross-computer processing locks, or centralized duplicate-order prevention. Those require a separately deployed coordination backend. Until that exists, employees must coordinate market ownership operationally and must not process overlapping order batches.

## Build validation

A Windows build is only considered ready to distribute after:
- GitHub Actions tests pass.
- Installer artifact is created.
- Installer is tested on a clean Windows PC.
- Desktop shortcut launches the application with `_internal` beside the executable.
- A sample conversion is tested and output files open from the app.
- Playwright browser launches successfully on a non-developer PC.
