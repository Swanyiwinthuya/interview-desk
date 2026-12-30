# Interview Desk

[Try the interactive demo](https://portfolio-taupe-ten-98.vercel.app/interview-desk/) · [Evaluation results](EVALUATION.md) · [Mac automation](AUTOMATION.md)

Recruiters often receive one message per interview date. Interview Desk combines those messages into one chronological LINE summary per position. When an earlier interview arrives later, the assistant updates the affected position and leaves other teams’ schedules alone.

## 1. Try the offline demo

Clone the repository or extract the ZIP and open **START.html** in a browser. It contains precomputed examples built from fictional email files. No accounts, network access or installation are needed.

1. Select **1 · First engineering email** in the demo inbox. Mali Chan appears on 31 July.
2. Select **2 · Sales arrives separately**. Pim Som appears in a separate LINE preview.
3. Select **3 · Earlier engineering date arrives**. Nina Tan and Arun Lee now appear before Mali Chan even though their email arrived last.
4. Select **Thai dates and review cases**. Two appointments share a start time. Open **Source emails** to see why the assistant flagged a mismatched position and skipped a message about interview tips.
5. Return to all emails and filter by role or date. Download the visible rows as CSV or an iCalendar file. Times use Bangkok local time in the CSV and UTC in the calendar. Calendar events include the start time only.

The preview uses historical dates from the exercise. The automatic monitor keeps appointments through the end of their Bangkok calendar day.

## 2. Run the actual parser

From the extracted folder, use Python 3.10 or newer. The core uses the standard library. On Windows, use `py -3` in place of `python3`.

```sh
python3 assistant.py
python3 -m unittest discover -b -v
python3 dashboard.py --port 0
```

The first command builds demo.html and prints the two schedules. The second runs the tests with simulated network calls. The third opens a loopback-only dashboard on an available port. Stop it with Control-C. On Mac, double-click Dashboard.command as a shortcut.

Choose **Import emails** to load .eml files. Import all four files from examples together to reproduce the Thai date, same-time warning, mismatch and skipped message. Each import replaces the dashboard view. This viewer cannot send messages. It reads up to 30 files, 3 MB each and 10 MB total. Keep real candidate information off shared screens.

## 3. Run the AI comparison

Start Ollama with the local all-minilm embedding model. The first command downloads it if necessary.

```sh
ollama pull all-minilm
python3 assistant.py --semantic
python3 evaluate.py --semantic
```

Alternatively, choose **Ollama · all-minilm** under Subject matching in the dashboard. The project uses pretrained embeddings and cosine similarity for English subject intent. The default offline classifier uses character trigrams. Thai intent matching uses trigrams in both modes. See [Evaluation](EVALUATION.md) for the examples, error analysis and limits.

## 4. Check the expected result

| Position | Date | Start | Candidate |
|---|---|---|---|
| AI Engineer | 30 Jul 2026 | 09:00 | Nina Tan |
| AI Engineer | 30 Jul 2026 | 14:30 | Arun Lee |
| AI Engineer | 31 Jul 2026 | 10:00 | Mali Chan |
| Sales & Marketing Trainee | 30 Jul 2026 | 11:15 | Pim Som |

The assignment’s unusual ordinal “31th” and extra space before the comma both work. The parser also accepts Thai month names and modern Buddhist Era years from 2500 through 2699. It subtracts 543 before checking the Gregorian date.

## 5. Connect accounts only for a private test

Use a Gmail account you are authorized to access. Create a Gmail label named InterviewTest and apply it to one to ten appropriate messages. Use a Google app password where permitted. Add your LINE Official Account as a friend. You need your own developer user ID and a Messaging API channel access token.

```sh
python3 connect.py
```

Choose 1 to preview labeled Gmail messages, 2 to verify your own LINE profile, or 3 to review a schedule and optionally send it to yourself. The last step requires typing `SEND TO ME`. Enter credentials only at local prompts. See [Google app passwords](https://support.google.com/accounts/answer/185833), [LINE setup](https://developers.line.biz/en/docs/messaging-api/getting-started/) and [finding a LINE user ID](https://developers.line.biz/en/docs/messaging-api/getting-user-ids/).

For a one-off batch with different team recipients, copy routes.example.json to routes.json and replace every placeholder with an authorized LINE destination. Preview with `python3 assistant.py --folder private`. The explicit `--send` flag enables delivery using LINE_TOKEN from the process environment. Review the folder and recipients first. Keep routes.json, exports and private mail out of source control. The macOS automatic monitor sends separate role summaries to one verified personal account.

## 6. Automate on macOS

See [Automation](AUTOMATION.md) to set up Gmail checks every 15 minutes, stop the job or remove the Keychain entry. After setup, open the read-only dashboard with `python3 dashboard.py --live --port 0`. The private view reads the local monitor snapshot once a minute. Reopen it from Terminal after refreshing the browser, because the session key is removed from the address bar. Never share the private view or its exports.

## Design and boundaries

| Stage | Implementation | Decision |
|---|---|---|
| Read | monitor.py, connect.py | Read-only IMAP and BODY.PEEK keep messages unread. The monitor scans new subject headers for interview or สัมภาษณ์. |
| Classify | intent.py, extract.py | Strip reply prefixes and separate intent from the position and date. Compare intent with labeled examples. |
| Extract | extract.py, calendar_invite.py | Parse MIME, tables, labeled fields or a supported Bangkok calendar subject. Flag invalid dates, times and conflicting positions. |
| Merge | monitor.py | Normalize position case, spacing and ampersands. Match a candidate, start time and position to suppress duplicates. |
| Deliver | assistant.py | Sort each position by start time, use a LINE retry key, and remember accepted messages. Only advance Gmail progress after success. |
| Review | dashboard.py, web/ | Render text safely, inspect source outcomes and flag identical start times. The preview does not change delivery. |

The monitor reads mail from any sender in its selected folder. Prefer a restricted folder for real recruiting data. It does not verify senders, parse attachments, reconcile cancellations, infer interview lengths or resolve renamed jobs. Review cases manually. A name change or reschedule may produce a new row. An optional local chat model for prose is available through `assistant.py --model MODEL_NAME`. Only the simulated chat response was tested. Automatic delivery uses the structured formats.

## Development

Run `python3 build_demo.py` after changing the examples or web assets. The automated tests use fictional data. A GitHub Actions workflow is included for Python tests. No passwords, personal mailbox contents, LINE credentials or production logs are needed to review the project.

AI assistance was used for implementation, debugging, test development and documentation. The end-to-end workflow was tested with a personal Gmail mailbox and a private LINE account.
