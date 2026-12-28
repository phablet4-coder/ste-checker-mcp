# Back Up the Hosted Server

This manual is for the developer who operates the hosted server.

## 1. Contents of a Backup

| File | Contents |
|---|---|
| `ste.sqlite` | Accounts, administrators, clients and tokens |
| `allowed-emails.txt` | The permitted email addresses |
| `env` | The server settings |

A backup does not contain the code, the dictionary or the certificate.
Keep your copy of the dictionary in a safe location.

A backup contains password hashes and administrator keys. Thus, the script encrypts it.

WARNING: Do not put the private key on the server. A person with the key and a backup can read the data.

## 2. Make the Key

Do these steps on your computer.

1. Make the key. Use a strong passphrase:

```bash
gpg --quick-gen-key "ste-backup" rsa3072 encr never
```

2. Export the public key:

```bash
gpg --armor --export ste-backup > backup-public.asc
```

3. Keep a copy of the private key in a safe location. Without it, you cannot read a backup.

## 3. Install

1. Send `backup-public.asc` and these files from `hosted/deploy/` to the server:
   - `ste-backup`
   - `ste-backup.service`
   - `ste-backup.timer`
2. On the server, run these commands in the folder that has the files:

```bash
sudo install -m 755 ste-backup /usr/local/sbin/ste-backup
sudo install -m 644 backup-public.asc /etc/asd-ste100/backup-public.asc
sudo install -m 644 ste-backup.service ste-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ste-backup.timer
```

3. Make the first backup and make sure that the file is there:

```bash
sudo systemctl start ste-backup
ls -l /var/backups/asd-ste100
```

## 4. Copy the Backups From the Server

A failure of the server can also erase the backups on it.
Each week, run this command on your computer:

```bash
scp "you@ste.example.com:/var/backups/asd-ste100/*.gpg" ~/ste-backups/
```

The server removes each backup after approximately 14 days.
The server does not tell you about a failure. Examine the dates of the files.

## 5. Restore

WARNING: An account that is new after the backup has no password in the restored data.
The first person who types that email address gets the account.

1. On your computer, open the backup in an empty folder:

```bash
gpg --decrypt ste-DATE.tar.gz.gpg | tar -xzf -
```

2. Remove the old sessions and tokens. Give the full path of the script:

```bash
bash /path/to/ste-backup scrub ste.sqlite
```

3. In `allowed-emails.txt`, remove each person that you removed after the backup.
4. Also remove each person who signed in for the first time after the backup.
5. Send `ste.sqlite` and `allowed-emails.txt` to the server.
6. On the server, run these commands in the folder that has the two files:

```bash
sudo systemctl stop asd-ste100
sudo rm -f /var/lib/asd-ste100/ste.sqlite-journal
sudo install -m 600 -o ste100 -g ste100 ste.sqlite allowed-emails.txt /var/lib/asd-ste100/
sudo systemctl start asd-ste100
```

7. If you removed a password after the backup, remove it again on the `/admin` page.
8. Add each person from step 4 again when that person can sign in.
9. Erase the decrypted files.

On a new server, run `deploy.sh install` before you restore.

## 6. Test

Do a test restore on a temporary server before you need one. Then do one at intervals of three months.
