# Connect to the Hosted `STE` Checker

This manual is for developers and writers who use the hosted checker from their own applications.

Server address: `https://ste.example.com/mcp`

This address is an example. Get the address of your server from the administrator.

Only persons on the list of the administrator can sign in to this server.

## 1. Before You Start

- Tell the administrator to add your email address to the list.
- Connect immediately after that. The first person who signs in with an address on the list gets the account.
- At your first connection, type a new password of 10 or more characters in the two password boxes.
- Subsequently, type the password only in the first password box.

## 2. Claude

1. Open `Settings`, then `Connectors`, then `Add custom connector`.
2. Type the server address and select `Add`.
3. Select `Connect` and sign in.

For a `Team` or `Enterprise` plan, the organization owner adds the connector first.

For `Claude Code`, do this step on each computer. Then type `/mcp` to sign in.

```bash
claude mcp add --transport http --scope user ste-hosted https://ste.example.com/mcp
```

## 3. `ChatGPT`

1. Add a custom connector with the server address. A paid plan is necessary.
2. Sign in.

## 4. `Gemini`

The `Gemini` web application has these conditions:

- Your age is 18 or more.
- Your location is the `United States`.
- You use the English language.
- You use a personal `Google` account. You cannot use accounts from your employer or your school.
- `History` is on.

The server rejects the usual `Gemini` connection. Thus, you must get a client identifier and a secret.

1. Go to `gemini.google.com`.
2. Open `Settings`, then `Connected Apps`. If you cannot find it, open `Personal Intelligence` first.
3. In `Custom apps`, type the server address.
4. Make sure that you see this message: `The Google redirect URL was rejected by the server`.
5. Select `Copy redirect URI`.
6. Send the address from step 5 to the administrator.
7. The administrator sends you a `Client ID` and a `Client secret`.
8. Put the two values in the boxes below `Additional settings`.
9. Select `Next` and sign in.

Keep the secret private. Do not give it to other persons.

The address from step 5 is different for each account. Each person must get a different pair of values.

Do this procedure one time for each `Google` account. The connection also operates on your other devices.

To use the checker, type `@` in a chat and select the application.

For a work account, an administrator of your organization can add the server in `Gemini Enterprise`.

## 5. Use the Checker

Tell your application to examine your text with the `STE` checker.

- The limit is 65,536 characters for each check.
- The limit is 4,000 characters for each line.
- The checker examines text only. It cannot open documents on your computer.
- A satisfactory result does not show that the text obeys all `STE` rules.

The administrator controls the list of permitted technical names.

## 6. If You Cannot Connect

- If you forget your password, tell the administrator to remove it. Then type a new password.
- After 5 incorrect passwords, wait 15 minutes.
- If a different application rejects the connection, send the message to the administrator.

`Copilot` and command-line tools other than `Claude Code` do not have a test result.
