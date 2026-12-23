# Release Notes: `v1.1.0`

## Parts

- A skill with a summary of the `ASD-STE100` writing rules.
- A command-line checker. Only `Python` is necessary.
- A local `MCP` server and an installation script for it.
- A hosted `MCP` server with sign-in for only the email addresses on a list.
- The server address is `https://stilus.adalta.app/mcp`.
- An `/admin` page with a password and a one-time code.

## Known Limits

- The repository does not include the `ASD` dictionary. Make it from your copy of the standard.
- The checker does not examine all `STE` rules.
- The hosted server does not make sure that a person owns an email address.
- The first person who signs in with an address on the list gets the account.
- An attack can make the hosted server slow or prevent new connections.
- The hosted server does not make backups.
