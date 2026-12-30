# Automatic Gmail to LINE checks on macOS

1. Double-click Automate.command in Finder, or run `python3 automate.py setup` in the project folder.
2. Choose 1 for new Inbox messages, including those without a label. Choose 2 to limit checks to messages newly added to InterviewTest. The folder must be visible in Gmail IMAP.
3. Enter your Gmail address, current 16-character app password, personal LINE user ID and Messaging API channel access token. Paste the secrets only at the hidden prompts. Replace previously exposed credentials first.
4. Verify the bot and recipient names before typing START. This enables automatic private pushes without per-message confirmation. Setup records the next Gmail UID, skipping existing mail. Running setup again starts a fresh baseline.
5. Expect “First check: Up to date. No new mail.” To test, send yourself a new message from a second account after setup. For option 2, apply InterviewTest after arrival. Use a new name or time for each test.

Subject

    Interview Appointment for AI Engineer on 20 Jan 2027

Body

    Candidate | Position | Time
    Demo Person | AI Engineer | 10:30

Wait 15 minutes or run the check command. Confirm receipt on your phone. LINE acceptance alone cannot confirm delivery.

## Controls

From Terminal, run `cd ~/Desktop/interview-assistant` first.

- `python3 automate.py status` shows whether launchd loaded the job, the last check and the last review entry.
- `python3 automate.py check` requests a live check immediately. It can send messages.
- `python3 automate.py stop` stops the job and removes login startup.
- `python3 automate.py resume` restarts from the saved position.
- `python3 automate.py remove` stops it and deletes the Keychain entry and cursor. It retains local scripts, review UIDs and duplicate history.

## Behavior and limits

The user LaunchAgent runs at login and every 900 seconds while your Mac is awake and logged in. It catches up on later runs for messages still in the selected folder, up to 100 emails per run. Inbox mode misses automatically archived messages. InterviewTest mode works with manual labeling or a Gmail filter. A server outage or locked Keychain may delay checks. Inspect status after restarting or updating Python.

The job reads subject headers using read-only IMAP. It fetches bodies for subjects containing interview or สัมภาษณ์ from any sender. It uses local Ollama all-minilm with a local text classifier fallback. Keep Ollama running for embeddings. It supports the project tables and the tested Bangkok calendar invitation format. Attachments and free-form mail aren't parsed. Review skipped matches in Gmail, especially cancellations and reschedules. The review log records time and folder-specific Gmail UIDs. It does not reconcile changes to previous appointments.

When a new appointment arrives, the monitor sends the full schedule for that position, including interviews from earlier checks. It sorts by Bangkok date and time and sends batches of up to 20 to your verified personal profile. Positions with no new appointments stay silent. Interviews remain through the end of their Bangkok calendar day. The next successful check removes expired entries without sending a message. The private cursor.json in the installation directory stores current names, positions, dates and times in plain text with owner-only permissions. Running remove clears this schedule. Changing the mailbox, folder or LINE recipient during setup starts a separate empty schedule. It includes names, dates, start times and roles. Identical slots already processed by the monitor are suppressed. A changed appointment can generate a new notification. Failed deliveries retry on the next check. No other teams are configured.

The local installation lives in ~/Library/Application Support/InterviewAssistant, with a launch plist under ~/Library/LaunchAgents/local.interview-assistant.private.plist. Credentials are stored together under local.interview-assistant.private in the login Keychain. Use a trusted Mac and Python installation. If login fails, check status and rerun setup with current credentials. Source edits require rerunning setup to copy the changes.
