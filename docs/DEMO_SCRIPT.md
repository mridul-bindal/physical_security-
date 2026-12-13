# Two-minute DataGuard demonstration

Start with a newly seeded demo database in two browser sessions. Sign in as `security` in one and `admin` in the other. Keep the admin overview open so live changes are visible.

| Time | Screen and action | Narration |
| --- | --- | --- |
| 0:00–0:18 | Show the overview and select Reception on the floor plan. Open **Simulate** for `REC-01`. | “DataGuard shows actual backend counters and the current state of each facility zone. The floor plan opens the door context for that zone.” |
| 0:18–0:40 | Submit `CARD-001` for a grant. Submit the same unknown badge three times and switch to the admin overview. | “The access engine grants the authorized credential. Three matching denials trigger an alarm and a correlated incident. The second session receives the updates live.” |
| 0:40–1:00 | Open the incident. Point out the three denial entries and the alarm. Collect event evidence and select **Verify integrity**. | “The investigation timeline links the relevant records from this door. The evidence snapshot is labeled simulated and verified against its stored SHA-256.” |
| 1:00–1:29 | Assign `security`, acknowledge, start investigation, and add a short note. Enter a root cause and corrective action, then resolve. | “The operator records findings and advances the case through the enforced lifecycle. Resolution requires a root cause and corrective action.” |
| 1:29–1:45 | Switch to the admin session, open the case, close it, and download the incident PDF. | “The administrator closes the case. The final PDF carries the timeline, evidence references, findings and measured response times.” |
| 1:45–2:00 | Open **Reports** and download today's operations PDF. Show the inspection risk matrix. | “The daily report summarizes database activity. The inspection matrix scores likelihood times impact and tracks corrective actions.” |

Example investigation note: “Reviewed the three access denials at Reception.” Root cause: “An unknown badge was repeatedly presented.” Corrective action: “Confirm visitor identification and brief the desk operator.”
