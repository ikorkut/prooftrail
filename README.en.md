<p align="center"><img src="docs/gorseller/kapak.en.webp" alt="ProofTrail logo: a single lit light among faint dots, and four steps: collect, connect, score, prove" width="100%"></p>

<p align="center"><a href="README.md">Türkçe</a> · <strong>English</strong></p>

<p align="center"><em>An investigation tool that works out what happened in your logs while you slept, and shows you where to look first, with the evidence.</em></p>

The interface and its screenshots are in Turkish, as are the other documents in this repository, so button names below are given in Turkish with the English in brackets.

## A dark room

Logs are like a dark room. What you are looking for is somewhere inside, but you don't know where to look.

ProofTrail switches on the light, follows the trail and says "look here first". It doesn't hide why it points there. And it always leaves the final decision to you.

## The problem: 61 lines waiting on your desk

One morning you come in and need to understand what happened on your systems overnight. Reading thousands of log lines one by one takes a long time, and the thing that matters slips past you.

A small example: the night below has only 61 lines. You have read the first 33: one scan alert and the same web error over and over. Your eyes are tired. The two records you really need are much further down: N039 and N040.

<p align="center"><img src="docs/gorseller/iki-sabah.en.webp" alt="On the left the raw log of 61 lines, on the right the 6 event groups drawn from it; at the top, scored 81.00, a new account using privileges right away" width="100%"></p>

## What happened that night?

| Time | What the logs show |
|---|---|
| 01:20 | A security tool reported that an address was scanning the web server. |
| 01:30 | The same address caused 32 web errors in 31 seconds. |
| 02:10 | A wrong password was entered for an account three times; the fourth attempt **got in**. |
| 02:30 | The web server's service account (`www-data`) used privileges. |
| 02:40 | A new account called `webadmin` was created. **158 seconds later** it used privileges. |
| 03:00 | On another machine, 20 files changed in 19 seconds. |

Is this an attack? It might be. But an employee who forgot their password, a new administrator account and a nightly backup leave the same trail. ProofTrail cannot tell which, and doesn't claim to. It gives you the trail, the evidence and a place to start.

> [!NOTE]
> This night is a made-up example: [`docs/gorseller/ornek_gece.csv`](docs/gorseller/ornek_gece.csv). Upload the file and you will see the same result yourself.

## How does it work?

Think of ProofTrail as a small detective bureau.

<p align="center"><img src="docs/gorseller/buro.en.webp" alt="Five steps: the doorkeeper, nine detectives, the red string, the scales, the narrator" width="100%"></p>

| Role in the bureau | What it does |
|---|---|
| **The doorkeeper** | Takes the file and sets aside broken and repeated lines. It never drops one silently; it tells you how many there were. |
| **Nine detectives** | Each one looks for one thing: one for wrong passwords, one for new accounts, one for mass file changes… |
| **The red string** | Ties related clues together into one event group. |
| **The scales** | Gives each group a score between 0 and 100 and shows where the score comes from. |
| **The narrator** | Writes down what happened, why it matters and **what we don't know yet**. |

![The Olay grubu (event group) page: in the sample file, a successful login after three failed ones, scored 80.50, high risk; below it a timeline of four events and two findings.](docs/gorseller/olay-grubu.webp)

## How it came about

I tested the first version with small files I had made myself, and everything worked. Then I gave it data someone else had prepared, and it saw none of the ten attack steps. I looked for the reason, added the missing rules, then froze the rules and tested again on data I had never opened. All the results, the bad ones included, are [below](#testing-with-external-data).

I learned one more thing: if a tool I put in between does not show a record, I cannot see it either. That is why there is also a converter that reads raw logs directly.

## Who it is for, and who it is not for

**Who it is for:** anyone looking back over the logs of a given period. For example one night
on a server, a few hours to examine after an incident, or the logs of a training
environment.

**Who it is not for:**

- It is not a SIEM that watches all of a company's data all the time. There is no live
  stream, no alerting and no automatic response.
- One analysis is one file of at most 10 MB. Jobs run one at a time, in order.
- There is no authentication. The application can only be opened from this computer (127.0.0.1).

## Quick start

### With Docker

```sh
git clone https://github.com/ikorkut/prooftrail.git
cd prooftrail
docker build -t prooftrail:0.1.0 .
docker volume create prooftrail-data
docker run -d --name prooftrail -p 127.0.0.1:8000:8000 -v prooftrail-data:/data \
  --read-only --cap-drop ALL --security-opt no-new-privileges \
  --memory 2g --pids-limit 200 --stop-timeout 40 prooftrail:0.1.0
```

Wait until it is ready. The health check first reports "healthy" after about 40 seconds:

```sh
until [ "$(docker inspect -f '{{.State.Health.Status}}' prooftrail)" = healthy ]; do sleep 2; done
```

### With Python 3.14

Python 3.14 is required. An older version is refused at install time; if the code is run
anyway, it fails with a syntax error, because it uses `except` with several exceptions and no
parentheses (PEP 758).

```sh
git clone https://github.com/ikorkut/prooftrail.git
cd prooftrail
python3.14 -m venv .venv
.venv/bin/pip install -c constraints.txt .
.venv/bin/python -m prooftrail --config config.toml
```

In another terminal, wait until it is ready:

```sh
until curl -fsS http://127.0.0.1:8000/api/v1/health; do sleep 1; done   # {"status":"ok"}
```

On Windows only the Docker route is supported (the start-up lock uses `fcntl`).

### Trying the sample file

Open `http://127.0.0.1:8000` in your browser and, on the **Yeni analiz başlat** (Start a new
analysis) page, choose **Örnek dosyayla dene** (Try with the sample file). Or upload the same
file through the API:

```sh
curl -F file=@src/prooftrail/web/ornek/guide_7rows.csv http://127.0.0.1:8000/api/v1/analyses
```

Expected result: of 7 lines, 5 valid events, 1 repeated line and 1 invalid line; **1 event
group, 80.50, high risk**, with two findings: "300 sn içinde 3 başarısız giriş." (a burst of
failed logins) and "Başarısız girişlerin ardından 60 sn içinde başarılı giriş." (a successful
login right after the failures). This result was reproduced on a clean clone, both ways.

## Analyse your own logs

ProofTrail reads seven-column CSV or JSON: `event_id, timestamp, source, asset_id,
event_type, severity (0-4), actor`. For Linux logs, `scripts/convert_raw_logs.py` converts
to this format using only the standard library. It recognises sshd logins, sudo and su,
useradd, Dovecot logins and 4xx responses in Apache/Nginx access logs.

```sh
.venv/bin/python scripts/convert_raw_logs.py \
  --input WEB-01:/var/log/auth.log --input WEB-01:/var/log/apache2/access.log \
  --offset +00:00 --yearless-before 2026-12-31 \
  --out olaylar.csv --summary ozet.json
```

- `--input ASSET:FILE` can be given more than once; `.gz` files are read too.
- Classic syslog lines carry no year and no time zone. Without `--offset` and
  `--yearless-before` the converter stops; it refuses to guess.
- Unrecognised lines are not dropped: `ozet.json` counts, per file, the lines written, the
  lines that are not events and the lines that were not understood.

## Nine rules

The thresholds are in `config.toml`. Details: [REQUIREMENTS.md](REQUIREMENTS.md) §4 and §8,
[ARCHITECTURE.md](ARCHITECTURE.md) §6.

| Rule | What it looks for | Which false alarm it can raise |
|---|---|---|
| FailedLoginBurst | At least 3 failed logins on the same account and machine within 300 s | A user who forgot their password |
| FailedThenSuccessfulLogin | A successful login within 300 s after such a run | Someone who mistyped their password a few times, then got in |
| CriticalSeverity | Every event with severity 4 | A source that uses its severity scale with a different meaning |
| MassFileChange | At least 20 file changes within 60 s | Backups, updates, syncing |
| SourceEscalation | Events in at least 3 different sources within 300 s, with severity rising at every step | An ordinary workflow; the sources' scales may not be comparable |
| WebErrorBurst | At least 30 web errors (4xx) from the same client on the same machine within 60 s | A broken page, deleted content, a monitoring bot |
| ScanAlert | Every alert that a security tool calls a "scan" | Any internet-facing system is scanned almost every day |
| ServiceAccountPrivilege | sudo or su with a service account (`www-data`, `postgres`…) | Maintenance work; su and sudo arrive with severity 1, so the score is low (17.50) |
| NewAccountPrivilege | A new account's first successful privilege change within 1 hour | A new employee given an account and sudo, installation scripts |

![The Genel bakış (overview) page: the five highest-risk event groups from two sample analyses, scored 81.00, 80.50, 80.50, 67.50 and 67.46, each row with the trail of the events that make up the group.](docs/gorseller/genel-bakis.webp)

## How the score is calculated

Three components are calculated for each event group:

```
R = 100 × [1 − (1 − 0.7·S) × (1 − 0.5·F) × (1 − 0.6·Q)]
S = highest severity among the group's evidence events / 4
F = 1 − 2^(−(n−1)/2), n = number of events in the densest window (0 without a frequency finding)
Q = 1 if there is a sequence finding (e.g. a successful login after failures); otherwise 0
```

In the sample file (E01–E04, same user and machine):

1. The highest severity is 2 (the failed logins): S = 2/4 = 0.5, so 1 − 0.35 = 0.65.
2. 3 failed logins in the 300 s window: F = 1 − 2^(−1) = 0.5, so 1 − 0.25 = 0.75.
3. A successful login after the failures: Q = 1, so 1 − 0.6 = 0.4.
4. R = 100 × (1 − 0.65 × 0.75 × 0.4) = 100 × (1 − 0.195) = **80.50**.

Levels: below 40 is low, 40–69.99 medium, 70 and above high. On the event group page you
can also see what the score would be without a component (51.25 without Q).

> [!IMPORTANT]
> 80.50 does not mean "an 80.5 percent chance of an attack". The score tells you what to look at first.

The weights (0.7 / 0.5 / 0.6) are experimental and have not been tuned on real data. The
score is an explainable risk index for deciding the order in which to look.

## Testing with external data

The rules were tested on two public synthetic data sets. The data is not in this
repository. An attack step counted as "caught" if a group had an evidence event inside its
time range; every match was also read by hand.

| Run | Data | Steps caught |
|---|---|---|
| First run (five rules) | AIT-ADS, russellmitchell | **0/10** |
| WebErrorBurst added, conversion fixed | AIT-ADS, russellmitchell | 3/10 (automatic criterion; on manual reading one was partial) |
| ScanAlert and ServiceAccountPrivilege added | AIT-ADS, five development scenarios | 20/49 |
| Rules frozen, unseen scenarios | AIT-ADS, fox, harrison, wardbeck | 12/30 (4/10 each) |
| Different tools, from Wazuh alerts | CAM-LDS, 7 scenarios | 3/145 |
| The same steps, from raw logs | CAM-LDS, 7 scenarios | 4/145 |

**What this does not prove:**

- AIT-ADS's eight scenarios are the same attack script. 4/10 means "when the same script is
  run again, these four stages show up"; it does not show that the rules work against other tools.
- The false alarm rate of the new rules could not be measured: AIT-ADS's quiet days had no
  events that would trigger them, and CAM-LDS has no normal user behaviour at all. The old
  rules were measured on quiet days: 14 FailedLoginBurst groups in 9 days of the development
  scenarios, none in 6 days of the unseen scenarios.
- Six stages are still missed (network scanning, webshell, password cracking, reverse shell,
  stopping a service, data exfiltration over DNS). A step that is caught may still score low (privilege escalation, 17.50).
- There are few scenarios. The results are a count, not a rate.

The main reason for the low CAM-LDS result is the data: in four of the seven scenarios the
attack's target is not visible in Wazuh; on the Wazuh route, 117 of the 145 steps leave no
trace in the data. In the raw-log run, hydra's password attempts showed up in the target
machine's `auth.log` through FailedLoginBurst; the login with the password it found joined
the same group through FailedThenSuccessfulLogin (82.40). On the Wazuh route the automatic
criterion had missed this step. The predictions were written before measuring; the ones
that failed are in the document too. Details: [docs/dis_veri.md](docs/dis_veri.md).

## Known limits and next steps

The full list of limits is in [REQUIREMENTS.md](REQUIREMENTS.md) §8, what is and is not
protected in [SECURITY.md](SECURITY.md), and a summary of 0.1.0 in [CHANGELOG.md](CHANGELOG.md).
The most important:

- An analysis uses only the events of the uploaded file; a run split across two files is not seen.
- The `actor` field carries either a user or an IP. The web scan (IP) and the privilege
  change (user) of the same attack stay in separate groups; they appear side by side only
  under "Aynı makinede başka gruplar" (other groups on the same machine), and that is not a
  claim that they are related.

  ![The "Aynı makinede başka gruplar" (other groups on the same machine) section of the event group page: four groups seen the same night on WEB-01, scored between 17.50 and 81.00; above them a note that no link between them is proven.](docs/gorseller/ayni-makine.webp)

- A report is built in memory. If its estimated memory exceeds `max_report_mb` (512), no
  report is produced; the web pages, which load the data page by page, still work.
- There is a single background worker, and the application runs as a single process. If the
  schema changes, an old database will not open (no migrations).

Next steps (details: [ROADMAP.md](ROADMAP.md) §7):

- Showing a long run of login failures as one group.
- A field that carries both the IP and the user.
- A scan rule that looks at many ports and machines being touched. It needs a port field and
  findings that span several machines; neither exists today.
- A new test with different tools and with data that includes normal user behaviour.
- English for the interface and the report texts.

## Architecture, API and tests

A modular single application: FastAPI, SQLite and SQLAlchemy, with one in-process worker.
Details: [ARCHITECTURE.md](ARCHITECTURE.md).

```
file (CSV or JSON, at most 10 MB)
  │   POST /api/v1/analyses
  ▼
ingest       validate, normalise; set aside repeated, conflicting and invalid lines
  ▼
analysis     nine plugins (plugins/) produce findings
  ▼
correlation  related findings merge into an event group
  ▼
risk         S, F, Q and the score; the scores without each component
  ▼
persistence  SQLite  ──►  reporting (JSON, CSV)  ·  REST API  ·  web interface
```

Main endpoints (under `/api/v1`):

| Endpoint | Returns |
|---|---|
| `POST /analyses` (multipart, field `file`) | 202 and a job id; the analysis runs in the background |
| `GET /analyses`, `GET /analyses/{job_id}` | Jobs, status and counters |
| `GET /analyses/{job_id}/findings` | Event groups, findings, scores, evidence |
| `GET /analyses/{job_id}/report?format=json\|csv` | The report |
| `GET /incidents` | Event groups across analyses, highest score first; page by page (`limit`, `offset`) |
| `GET /health` | `{"status": "ok"}` |

Errors share one format: `{"error": {"code": ..., "message": ..., "job_id": ...}}`.

Tests:

```sh
.venv/bin/pip install -c constraints.txt -e ".[dev]"
.venv/bin/python -m pytest -m "not slow"   # 1,385 tests, 4-11 min on a 4 GB machine
.venv/bin/ruff check . && .venv/bin/mypy
```

The 5 tests marked `slow` time runs on 10 MB files; run them separately with
`pytest -m slow`. Results, the 10 MB measurement and what was not tested:
[TEST_REPORT.md](TEST_REPORT.md).

## The role of AI

The code was written with Claude Code. The goal, the decisions, the design direction and the
experiments are mine. Which tool suggested what, and what was accepted or rejected, is
recorded in [AI_USAGE_LOG.md](AI_USAGE_LOG.md).

## Credits and licences

**Data sets** (not in the repository; used only for testing, CC BY 4.0):

- AIT Alert Data Set (AIT-ADS), Zenodo 8263181. Landauer, M., Skopik, F., Wurzenberger, M.
  (2024): *Introducing a New Alert Data Set for Multi-Step Attack Analysis.* Proceedings of
  the 17th Cyber Security Experimentation and Test Workshop.
  Landauer, M., Skopik, F., Frank, M., Hotwagner, W., Wurzenberger, M., Rauber, A. (2023):
  *Maintainable Log Datasets for Evaluation of Intrusion Detection Systems.* IEEE TDSC 20(4),
  3466–3482.
- Cyber Attack Manifestations - Log Data Set (CAM-LDS) v2, Zenodo 18861762. Landauer, M.,
  Hotwagner, W., Boenke, T., Skopik, F., Wurzenberger, M. (2026): *CAM-LDS: Cyber Attack
  Manifestations for Automatic Interpretation of System Logs and Security Alerts.*
  International Journal of Information Security 25(5). doi:10.1007/s10207-026-01318-x

**Fonts** (shipped with the interface under the SIL Open Font License 1.1; the licence texts
are in `src/prooftrail/web/fonts/`): Instrument Sans (The Instrument Sans Project Authors),
JetBrains Mono (The JetBrains Mono Project Authors).

**Python dependencies** (downloaded at install time, not in the repository): FastAPI,
SQLAlchemy, pydantic, anyio, h11, annotated-types, annotated-doc, typing-inspection (MIT);
uvicorn, Starlette, click, idna (BSD-3-Clause); python-multipart, opentelemetry-api
(Apache-2.0); typing_extensions (PSF-2.0). The versions are in `constraints.txt`.

**ProofTrail** is released under the MIT licence: [LICENSE](LICENSE).
