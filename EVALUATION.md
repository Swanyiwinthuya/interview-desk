# Evaluation and test evidence

## What was verified

A private Gmail and LINE trial used two AI Engineer emails in separate polling cycles. The first supplied two interviews for 20 January 2027. The second added two for 22 January. The recipient confirmed one updated four-person message. A third email contained two Sales & Marketing Trainee rows in reverse time order. The recipient confirmed a separate summary, and the saved engineering count stayed at four. This tested a single personal LINE destination. Distinct team destinations were exercised with simulated requests.

One real Gmail message initially failed because it included both a plain-text table and HTML div elements. The parser now tries the HTML table first, then the plain-text alternative, and reconstructs visible lines in HTML-only messages. The regression cases live in test_gmail.py.

## Subject classification

Run `python3 evaluate.py --semantic` with local Ollama to reproduce the comparison. The dataset in evaluate.py has 12 scheduling phrases and 12 other phrases, all followed by the same position and date. A true positive is a scheduling subject classified as a booking. Precision measures how many accepted subjects were bookings. Recall measures how many bookings were accepted.

| Pipeline | True positives | False positives | False negatives | True negatives | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| Character trigrams and rules | 10 | 0 | 2 | 12 | 100% | 83.3% |
| Local all-minilm and rules | 11 | 0 | 1 | 12 | 100% | 91.7% |

These are development results. The same small synthetic set helped identify false positives and tune the exclusion rules. The scores cannot establish general accuracy on a real mailbox. The test measures English subject classification only. Thai text, table extraction, mailbox polling and delivery have separate functional tests.

The trigram classifier missed “Candidate interview timetable” and “First round interview”. The embedding classifier caught both but missed “Interview slots”. Before adding exclusion rules, it also accepted “Interview coaching” and “Interview questions”. Both pipelines now exclude common advice and feedback phrases before comparing examples. The similarity thresholds are 0.65 for trigrams and 0.72 for embeddings. A similarity score is not a calibrated probability.

## Reproduction

- Run `python3 -m unittest discover -b -v` to exercise extraction, inbox reads, role separation, state persistence, delivery retries, private snapshots and dashboard imports without live accounts.
- Run `python3 -m unittest -b -v test_multi_email` for a focused demonstration of separate polling cycles, changed recipients, failed delivery and expiry. The clock is fixed so historical exercise dates remain reproducible.
- Open START.html and compare the arrival sequence with the sample emails. The static viewer uses precomputed snapshots. The Python dashboard processes the files on demand.
- A calendar export of the four sample appointments produced four UTC start times. For example, Nina’s 09:00 Bangkok interview became 02:00 UTC on 30 July. The CSV retained the original local time.

For a larger trial, freeze the thresholds first, collect consented and anonymized messages from additional senders, split by sender and report field-level and whole-schedule accuracy separately. Include cancellations, quoted replies and interviews that cross time zones.
