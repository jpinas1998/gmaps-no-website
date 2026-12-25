# Security

To report a problem, use **Security → Report a vulnerability** in this repository instead of opening a
public issue. Only the latest version is maintained.

## How it is protected

- The browser runs with Chromium's sandbox on and without any signed-in account.
- The dashboard only listens on `127.0.0.1` and rejects requests that come from other sites. It has no
  password, so do not expose it to a network.
- Text from outside is never run as code in the dashboard, and formulas are neutralised when exporting.
- Dependencies are checked for known vulnerabilities on every change and once a week.
