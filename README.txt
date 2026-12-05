StudyShelf (phone version). All files are in one list so you can upload them from a phone.

1. Unzip this file in your phone's Files app.
2. On github.com make a Public repository.
3. Tap Add file, then Upload files. Choose ALL the files from the unzipped folder (not the zip). Tap Commit changes.
4. Tap update.yml, then the pencil. In the name box, click at the very start and type  .github/workflows/  so it reads
   .github/workflows/update.yml   Then tap Commit changes.
5. Settings, Pages, Source: GitHub Actions.
6. Settings, Secrets and variables, Actions: add a secret BOT_TOKEN (the token from @BotFather).
7. Add your bot as an admin of your Telegram channel. Post a short video (20 MB or less).
8. Actions, Update site, Run workflow. Open the run and copy your channel id (starts with -100) from the log.
9. Add a second secret CHANNEL with that id. Run the workflow again.
10. Open the website link shown on the run.
