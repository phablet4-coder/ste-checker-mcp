# Operate the Hosted Server

This manual is for the developer who installs and operates the hosted server.
Users must read [CONNECT.md](../CONNECT.md).

## 1. Parts

- `server.py` gives the `MCP` endpoint and the sign-in page.
- `auth.py` keeps the accounts and the tokens.
- `admin.py` gives the `/admin` pages.
- `deploy/` contains the installation script and the server configuration.

The server is `Ubuntu` 24.04 with `nginx` and a certificate from `Let's Encrypt`.

## 2. Build and Install

The package includes your local copy of the dictionary. Do not give the package to other persons.

1. Commit your changes.
2. Build the package on your computer:

```bash
bash hosted/deploy/package.sh
```

3. Send `dist/ste-release.tar.gz` to the server.
4. In an empty folder that only `root` can read, run `tar -xzf` on the package.
5. Run these commands on the server:

```bash
sudo bash hosted/deploy/deploy.sh check
sudo bash hosted/deploy/deploy.sh install
sudo bash hosted/deploy/deploy.sh verify
```

Put `STE_HOST=ste.example.com` after `sudo` in each of these commands. Use the name of your server.

To go back to the previous release, run `deploy.sh rollback`.

## 3. Administrator Account

Do this on the server to make or replace an administrator of `/admin`:

```bash
sudo ste-admin admin-setup name@example.com
```

Type the key in your authenticator application. The key has letters and the digits 2 to 7 only.

## 4. Users

Use `https://ste.example.com/admin` to add or remove a person, or to remove a password.

## 5. `Gemini` Client Credentials

A user sends you the address from `Copy redirect URI`.

1. Make sure that the person is on the list of addresses.
2. Make sure that the address starts with `https://oauth-redirect.googleusercontent.com/`.
3. Run this command. Keep the single quotation marks:

```bash
sudo ste-admin add-client 'PASTE_ADDRESS_HERE'
```

4. Send the two values to that person in a private message.

Do not add a shared `Google` host to `STE_REDIRECT_HOSTS`. If you do, other customers of that host can get the sign-in of your user.

The command shows the secret one time only. There is no command to remove one pair of values.

## 6. Refused Applications

To find an address that the server rejected:

```bash
sudo journalctl -u asd-ste100 | grep "registration refused"
```

## 7. Technical Names

Add words to `project-terms.yaml`. Then build and install again.

## 8. Limits

- The installation does not set up backups. Read [BACKUP.md](./BACKUP.md).
- The server does not make sure that a person owns an email address.
