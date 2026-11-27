# PROJECT AUDIT & DEVELOPMENT ROADMAP — Magnet AXIOM 10 Hybrid Forensic Orchestration Suite

- **Geprüftes Repository:** `https://github.com/u1092047062-dotcom/MAGNET-AXIOM-10-HYBRID-WORKFLOW-.git`
- **Audit-Basis (Read-Only):** Branch `main` @ Commit `942c995` (42 getrackte Dateien, ~5.299 LOC)
- **Sicherungs-Branch dieses Audits:** `antigravity/audit-roadmap`
- **Audit-Datum (UTC):** `2026-11-27`
- **Prüfmodus:** Strikter Read-Only-Modus für Quellcode (0 Änderungen an bestehenden Projektdateien)

---

## 1. Executive Summary & Projekt-Reifegrad-Scorecard

Die **Magnet AXIOM 10 Hybrid Forensic Orchestration Suite** besitzt ein sehr sauberes, modulares Fundament für die hybride Auslagerung rechenintensiver Forensik-Lasten vom lokalen Edge-Node (**Wortmann Terra Mobile 1776P**, 16 GB RAM) auf Remote-/Cloud-Worker. Die Trennung der 5 Kernmodule (`edge_ingestor`, `cloud_orchestrator` + `quota_guard`, `axiom_runner`, `examine_bridge`, `coc_ledger`), die vorkonfigurierte 4-Stufen-Profil-Matrix (`FREE_OSS`, `BUDGET_FINOPS`, `PRO_ENTERPRISE`, `CUSTOM_FLEX`) sowie die durchgängige `DRY_RUN`-Simulierbarkeit sind konzeptionell stark gelöst.

Der tiefgehende Code-, Sicherheits- und Infrastruktur-Audit deckt jedoch **entscheidende Lücken beim Übergang von `DRY_RUN` nach `LIVE`** sowie **konkrete Sicherheits- und Forensik-Integritätsrisiken** auf, die vor dem ersten produktiven Einsatz mit realen Beweismitteln zwingend behoben werden müssen:

1. **Forensik-Integrität (`Kritisch`):** `cloud-worker/axiom_runner.py` (Z. 80–96, 159–168) schreibt im `LIVE`-Modus direkt eine eigene Tabelle `worker_stages` in Magnet AXIOMs `.mfdb`-SQLite-Datenbank – das gefährdet sowohl die `AXIOM Examine`-Kompatibilität als auch die gerichtliche Verwertbarkeit.
2. **Sicherheit (`Kritisch`/`Hoch`):** Mehrere **Path-Traversal-Vektoren** in `api.py`, `examine_bridge.py`, `coc_ledger.py` und `quota_guard.py` über unsanitized `case_id` / `evidence_filename`; **DOM-XSS** im lokalen Dashboard (`web-dashboard/app.js`); fehlender **CSRF-/Origin-Schutz** auf der lokalen Control-Plane; **GitHub-Deploy-Token im Klartext** in `.git/config` auf dem Worker (`bootstrap_worker.ps1`).
3. **LIVE-Mode-Parität (`Kritisch`/`Hoch`):** Cloud-Provisioning (`AWS`/`Azure`/`Hetzner`), Remote-Worker-Dispatch, echte Remote-SHA-256-Verifizierung nach Live-Upload sowie `ExamineBridge`-Ausführung sind derzeit noch als `DRY_RUN`-Simulation oder Platzhalter-String implementiert.
4. **Cloud/IaC-Fehlkonfigurationen (`Hoch`):** `infra-iac/pro-enterprise-worm/main.tf` verwendet `r6i.8xlarge` (hat **keinen** lokalen NVMe Instance Store – dafür wird **`r6id.8xlarge`** benötigt!) und WORM-Modus `GOVERNANCE` statt `COMPLIANCE`; beiden AWS-Templates fehlen `IMDSv2`, IAM Instance Profiles und KMS CMKs.
5. **Performance & Architektur (`Hoch`/`Mittel`):** Synchrone, blockierende HTTP-Ausführung von `run_case()` in `api.py`, O(N) `verify_chain()`-Scan bei jedem Dashboard-Refresh, ungenutzte Dependencies (`watchdog`, `aiofiles`, `pydantic-settings`) und fehlende CI/CD-Qualitätsgates.

### Projekt-Reifegrad-Scorecard (Ist-Zustand v1.0.0)

| Dimension | Score | Reifegrad | Begründung (faktenbasiert) |
| :--- | :---: | :--- | :--- |
| **Architektur & Modularität** | **7,5 / 10** | Gut (DRY_RUN) / Ausbaufähig (LIVE) | Klare 5-Modul-Trennung & 4-Tier-Adapter-Design (`config/profiles.json`, `profiles.py`); jedoch noch fehlende echte Provider-Implementierungen & fehlender Background-Job-Executor für `LIVE`. |
| **Code-Qualität & Wartbarkeit** | **6,5 / 10** | Solide Basis | Saubere Pydantic-Modelle & Typ-Annotationen; aber ~50 Zeilen Code-Duplikat in `cloud_orchestrator.py` (Z. 321–438), 3 ungenutzte Pakete in `pyproject.toml`, fehlende Concurrency-Locks. |
| **Performance & Skalierbarkeit** | **6,0 / 10** | Edge-tauglich, aber blockierend | Positiv: 4 MB Streaming-Hashing (< 150 MB Daemon-RAM). Negativ: synchrones `start_job()` blockiert FastAPI, `verify_chain()` liest gesamte CoC-DB pro Poll, kein SSE/WebSocket-Streaming. |
| **Sicherheit & Forensik-Integrität** | **4,5 / 10** | **Nachbesserung nötig** | Gute Ansätze (`.gitignore`, SQLite-Append-Only-Trigger, Zero-Public-RDP-Konzept), aber kritische Risiken: Path Traversal, DOM-XSS, fehlender CSRF-Schutz, `.mfdb`-Schema-Mutation, Klartext-Token in `.git/config`, IMDSv1. |
| **Tests & Verifikation** | **6,0 / 10** | Happy-Path abgedeckt | 7/7 E2E-Tests (`pytest`) für Flows A/B/C grün (~1,9s); aber 0 Security-/Negativtests, 0 CLI-Tests, 0 Concurrency-Tests, 0 IaC-Validierung. |
| **DX, CI/CD & Dokumentation** | **6,5 / 10** | Gute Doku, fehlende CI | Sehr klare `README.md`, `MANUAL_SETUP_TODO.md`, Windows-`.bat`-Starter; aber kein GitHub Actions CI, kein Linter (`ruff`), kein Lockfile, keine `AGENTS.md`. |
| **Gesamt-Score** | **6,2 / 10** | **Starker Prototyp → Produktionshärtung erforderlich** | Exzellente Vorlage & Simulationssuite; mit gezielten Fixes (Stufe 1 + 2) direkt auf echtes Forensik-Produktionsniveau hebbar. |

### Architektur- & Abhängigkeitsdiagramm (Ist-Zustand inkl. identifizierter Bruchstellen)

```mermaid
flowchart TD
    subgraph Edge["Lokaler Edge-Node (Wortmann Terra Mobile 1776P - 16 GB RAM)"]
        UI["web-dashboard (index.html, app.js)\nWARN: DOM-XSS in innerHTML"]
        API["local_agent/api.py (FastAPI :8740)\nWARN: Synchrones start_job, kein CSRF, Path Traversal"]
        CLI["local_agent/cli.py (Typer CLI)"]
        PIPE["local_agent/pipeline.py (HybridForensicPipeline)\nWARN: O(N) verify_chain pro Poll, In-Memory cases"]
        PROF["local_agent/profiles.py + config/profiles.json\n4 vorkonfigurierte Tiers"]
        ING["local_agent/edge_ingestor.py\nWARN: watchdog ungenutzt, LIVE remote_sha256 ungeprueft"]
        ORCH["local_agent/cloud_orchestrator.py\nWARN: LIVE Provision/Dispatch fehlt"]
        QG["local_agent/quota_guard.py\nAtomic resume_state.json"]
        EXB["local_agent/examine_bridge.py\nWARN: RDP-Injection & kein LIVE Launch"]
        COC["local_agent/coc_ledger.py (SQLite WAL + JSONL)\nWARN: Kein BEGIN IMMEDIATE, kein RFC 3161 TSA"]
    end

    subgraph Cloud["Remote / Cloud Worker & IaC"]
        IAC["infra-iac/* (OpenTofu + MinIO Compose)\nWARN: r6i ohne NVMe, IMDSv1, GOVERNANCE statt COMPLIANCE"]
        BOOT["cloud-worker/bootstrap_worker.ps1\nWARN: Deploy-Token im Klartext in .git/config"]
        RUN["cloud-worker/axiom_runner.py + axiom_wrapper.ps1\nKRITISCH: Mutiert .mfdb in LIVE, CLI-Flags pruefen"]
        WD["cloud-worker/quota_watchdog.py + idle_shutdown_daemon.py\nWARN: Single-Tick, IMDSv1, Shutdown wartet nicht auf Flush"]
    end

    UI -->|"HTTP JSON (Polling)"| API
    CLI --> PIPE
    API --> PIPE
    PIPE --> PROF
    PIPE --> ING
    PIPE --> ORCH
    PIPE --> QG
    PIPE --> EXB
    PIPE --> COC
    ORCH -.->|"Bruchstelle: In LIVE noch kein SSM/PSRP Dispatch"| RUN
    IAC -.->|"Provisioniert Infra"| BOOT
    BOOT --> RUN
    WD -->|"pause_signal.flag"| RUN
```

---

## 2. Detaillierte Audit-Ergebnisse (Ist-Zustand)

### A. Bewährte Stärken (unbedingt erhalten!)
1. **4-Tier-Multi-Profil-Architektur (`config/profiles.json`, `local_agent/profiles.py`, `.env.example`):** Saubere Entkopplung über Enums (`StorageBackend`, `ComputeBackend`, `VmSizeTier`, `TunnelBackend`, `ExamineMode`, `LicenseMode`) mit persistenter `.env`-Aktualisierung ohne Verlust anderer Profil-Sektionen.
2. **Ressourcendisziplin auf dem Terra 1776P (`edge_ingestor.py:64-96`, `pipeline.py:382-383`):** Bounded 4 MB Chunked Buffered I/O für SHA-256 & MD5; Daemon-RAM-Telemetrie verifiziert deutlich unter 150 MB.
3. **Append-Only CoC-Ledger mit Hash-Verkettung (`coc_ledger.py:90-108, 111-114`):** SQLite-Trigger blockieren `UPDATE`/`DELETE` auf DB-Ebene; SHA-256-Verkettung (`prev_entry_hash` → `entry_hash`) + JSONL-Spiegel + HTML/Markdown-Berichtsexport (im HTML-Report bereits korrekt mit `html.escape()` abgesichert).
4. **Atomarer `resume_state.json`-Mechanismus (`quota_guard.py:187-194`, `axiom_runner.py:47-52`):** Schreibvorgänge über `.tmp` + `os.replace()` verhindern korrupte Checkpoints; SQLite WAL `PRAGMA wal_checkpoint(TRUNCATE)` + `PRAGMA integrity_check` ist im Test verifiziert.
5. **Strikte Git- & Secret-Hygiene (`.gitignore`):** Umfassender Ausschluss von `.env`, Keys, VPN-Configs, Forensik-Containern, `.mfdb`, lokalen DBs und IaC-State.

### B. Identifizierte Schwachstellen, Risiken & Engpässe

| Nr. | Schweregrad | Kategorie | Fundstelle (Datei & Zeilen) | Konkreter Befund & Auswirkung |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **Kritisch** | Forensik-Integrität | `cloud-worker/axiom_runner.py:80-96, 159-168` | Schreibt im `LIVE`-Modus direkt eine benutzerdefinierte Tabelle `worker_stages` in Magnet AXIOMs `.mfdb`-Datei. Risiko von **`.mfdb`-Korruption**, Inkompatibilität mit `AXIOM Examine` und **Beweisunverwertbarkeit vor Gericht**. |
| 2 | **Kritisch** | Security (Path Traversal) | `local-agent/local_agent/api.py:88-89, 102, 162-167`<br>`local-agent/local_agent/examine_bridge.py:69, 100`<br>`local-agent/local_agent/coc_ledger.py:333, 400`<br>`local-agent/local_agent/quota_guard.py:185` | `case_id`, `evidence_filename` und `filename` werden unvalidiert per `/` an Verzeichnisse angehängt. Ein Wert wie `../../.env` erlaubt Lesen/Hochladen beliebiger Dateien oder Überschreiben von Dateien außerhalb von `staging_evidence/` und `reports_output/`. Zudem erlaubt `\n` in `case_id` eine **RDP-Direktiven-Injection** in `AXIOM_Examine_{case_id}.rdp` (`examine_bridge.py:70-82`). |
| 3 | **Kritisch** | Architektur / LIVE-Lücke | `local-agent/local_agent/cloud_orchestrator.py:142-182, 247-492`<br>`local-agent/local_agent/edge_ingestor.py:188, 244-245`<br>`local-agent/local_agent/examine_bridge.py:95, 106-144` | Im `LIVE`-Modus sind AWS/Azure/Hetzner-Provisioning, Worker-Deallokation, Remote-Skript-Dispatch und Examine-Start nicht real implementiert; `edge_ingestor.py:188` enthält den Literal-Platzhalter `https://<storage_account>.blob.core.windows.net/...`; `edge_ingestor.py:244` behauptet `remote_sha256 == local_sha256` ohne echte Remote-Prüfung. |
| 4 | **Kritisch** | Forensik / Tool-Fit | `cloud-worker/axiom_runner.py:141-157`<br>`local-agent/local_agent/cloud_orchestrator.py:92-110` | `AxiomProcess.exe` ist primär eine GUI-Anwendung; CLI-/API-Orchestrierung erfolgt je nach Lizenz über **Magnet AUTOMATE / Automate Essentials** oder spezifische Prozess-Parameter. Fest verdrahtete Fantasie-Flags (`--stages`, `--sqlite-wal-safe`) scheitern im realen AXIOM-10-Betrieb ohne konfigurierbaren Engine-Adapter. |
| 5 | **Hoch** | Security (DOM-XSS) | `web-dashboard/app.js:48-61, 84-91, 156-165, 173-182` | Unescapte Template-Strings via `.innerHTML` für `case_id`, `evidence_filename`, `pause_resume_event` etc. Ein manipulierter Dateiname auf einem beschlagnahmten Datenträger (`<img src=x onerror=...>`) führt JS im Browser des Ermittlers aus und kann über die lokale API Aktionen auslösen. |
| 6 | **Hoch** | Security (CSRF / Local API) | `local-agent/local_agent/api.py:48-169` | Keine Authentifizierung (Per-Session-Token) und keine `Origin`/`Host`-Header-Prüfung. Jede beliebige geöffnete Webseite im Browser kann per Cross-Origin-POST oder DNS-Rebinding auf `127.0.0.1:8740` im `LIVE`-Modus kostenpflichtige `r6i.8xlarge`-VMs starten oder Profile umschalten. |
| 7 | **Hoch** | Security (Secret Leak) | `cloud-worker/bootstrap_worker.ps1:38-43` | `$AuthUrl = "https://x-access-token:$DeployToken@..."` wird an `git clone` übergeben und dadurch dauerhaft im **Klartext in `.git/config`** auf dem Worker gespeichert. |
| 8 | **Hoch** | Cloud / FinOps / IaC | `infra-iac/pro-enterprise-worm/main.tf:72, 100, 109-117`<br>`infra-iac/budget-spot-r2/main.tf:83-109`<br>`infra-iac/free-oss-minio-wol/docker-compose.yml:13-14` | 1) `r6i.8xlarge` besitzt **keinen** lokalen NVMe Instance Store (erst **`r6id.8xlarge`** bietet 1×1.900 GB NVMe); stattdessen allokiert `main.tf:110` ein teures 1-TB-`gp3`-EBS (12.000 IOPS), das auch bei gestoppter VM Kosten verursacht.<br>2) `worm_lock` nutzt `GOVERNANCE` (löschbar durch Admin) statt `COMPLIANCE` (Kommentar Z. 4 widerspricht Code Z. 72) und fehlt `depends_on` auf `worm_versioning` sowie eine TLS-Only-Bucket-Policy.<br>3) Kein `metadata_options { http_tokens = "required" }` (IMDSv2), kein IAM Instance Profile, keine KMS CMK.<br>4) MinIO Compose hat harte Default-Fallback-Passwörter (`change_me_...`) und kein TLS. |
| 9 | **Hoch** | Performance / Concurrency | `local-agent/local_agent/api.py:98-129`<br>`local-agent/local_agent/pipeline.py:217-239, 384` | `start_job()` blockiert synchron den HTTP-Thread über die gesamte Upload- & Laufzeit; `Pause Now` kann keinen laufenden Job unterbrechen. `get_dashboard_state()` ruft bei jedem Poll `verify_chain()` (`O(N)` Full-Table-Hash) auf. |
| 10 | **Hoch** | Worker-Watchdog-Timing & IMDSv1 | `cloud-worker/quota_watchdog.py:20-25, 55-68`<br>`cloud-worker/idle_shutdown_daemon.py:29-48` | 1) AWS Spot IMDS-Abfrage nutzt **IMDSv1** (scheitert bei modernem IMDSv2-Zwang).<br>2) `signal_graceful_pause()` feuert sofort `shutdown /s /t 60`, ohne zu warten, bis `axiom_runner.py` die laufende Stage geflusht und `resume_state.json` ins Object Storage hochgeladen hat.<br>3) Beide Skripte sind Single-Tick-Tools ohne Daemon-Loop oder Windows-Service-/Task-Registrierung in `bootstrap_worker.ps1`. |
| 11 | **Mittel** | Forensik / Concurrency | `local-agent/local_agent/coc_ledger.py:121-185` | Kein `BEGIN IMMEDIATE`-Transaktionslock zwischen `_last_hash()` und `INSERT` → parallele Requests können die Hash-Chain forken. Zudem kein externes kryptografisches Anchoring (z. B. RFC 3161 TSA), sodass lokales Löschen der SQLite-Trigger und Neuhashing unentdeckt bliebe. |
| 12 | **Mittel** | Code-Qualität / Tech Debt | `local-agent/local_agent/cloud_orchestrator.py:321-438`<br>`local-agent/local_agent/config.py:182, 311-328`<br>`pyproject.toml:10-16` | ~50 Zeilen kopierter Checkpoint-Code; nicht-atomares `worker_cp.write_text()`; nicht-atomares `persist_env_updates()` ohne Newline-Guard; 3 installierte, aber ungenutzte Pakete (`watchdog`, `aiofiles`, `pydantic-settings`); fehlendes Dependency-Lockfile (`StarletteDeprecationWarning` durch unpinned `starlette 1.10.0` + `httpx 0.29.0`). |
| 13 | **Mittel** | DX / Testing / CI | Repository-weit | Keine GitHub Actions CI/CD-Pipeline (`.github/workflows/`), kein Linter/Typechecker (`ruff`, `mypy`), kein IaC-Security-Scan (`trivy`/`checkov`), keine `AGENTS.md`, keine Security-/CLI-/Concurrency-Tests; `pipeline.cases` überlebt Daemon-Neustarts nicht vollständig (nur pausierte Fälle werden geladen). |
| 14 | **Niedrig** | UX / Barrierefreiheit | `web-dashboard/index.html`, `web-dashboard/app.js` | Keine Fehler-Toasts (unbehandelte `fetch`-Exceptions verschwinden in der Konsole), keine `aria-live`-Statusregionen, kein automatisches Live-Update (kein Polling/SSE), kein Tastaturfokus-Indikator auf `.profile-card`-Divs (sollten `<button>` sein). |

---

## 3. Katalog: Optimierungen & Verbesserungen (`[OPT-xx]`)

### Übersichtstabelle

| ID | Priorität | Bereich | Titel | Aufwand | Impact | Risiko |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: |
| `[OPT-01]` | **Kritisch** | Forensik | `.mfdb` niemals mutieren: Sidecar-State-DB (`orchestrator_state.sqlite3`) trennen | S | Sehr hoch | Niedrig |
| `[OPT-02]` | **Kritisch** | Security | Strikte Input-Validierung (`case_id`, `filename`), Path-Containment & RDP-Sanitizing | S | Sehr hoch | Niedrig |
| `[OPT-03]` | **Kritisch** | Security | DOM-XSS in `web-dashboard/app.js` eliminieren + CSP-Header & CSRF/Session-Token | S–M | Sehr hoch | Niedrig |
| `[OPT-04]` | **Kritisch** | Forensik / Arch | Pluggable AXIOM Engine Adapter (CLI-Template / Magnet Automate API / Dry-Run) | M | Sehr hoch | Mittel |
| `[OPT-05]` | **Hoch** | Security | `bootstrap_worker.ps1`: GitHub-Token via ephemeral `http.extraHeader` statt `.git/config` | S | Hoch | Niedrig |
| `[OPT-06]` | **Hoch** | Cloud / IaC | IaC-Härtung: `r6id.8xlarge` (echtes NVMe), WORM `COMPLIANCE`, IMDSv2, IAM Role, KMS, MinIO ohne Default-PW | M | Sehr hoch | Niedrig |
| `[OPT-07]` | **Hoch** | Performance / UX | Async Background-Job-Manager + Echtzeit-SSE-Streaming statt blockierendem HTTP-POST | M | Sehr hoch | Mittel |
| `[OPT-08]` | **Hoch** | Worker / FinOps | Worker-Watchdog auf IMDSv2 + Daemon-Loop + Flush-Wait-Barrier vor VM-Shutdown | M | Hoch | Niedrig |
| `[OPT-09]` | **Hoch** | Forensik | Echte Remote-SHA-256-Verifizierung im `LIVE`-Upload + Azure-Account-Konfiguration | S–M | Hoch | Niedrig |
| `[OPT-10]` | **Mittel** | Reliability | `coc_ledger.py`: `BEGIN IMMEDIATE`-Lock + inkrementelles Chain-Caching (O(1) pro Poll) | S | Hoch | Niedrig |
| `[OPT-11]` | **Mittel** | Code-Qualität | Refactoring: Checkpoint-Helper deduplizieren, atomares `.env`-Write, ungenutzte Deps bereinigen, `pydantic-settings` nutzen | S | Mittel | Niedrig |
| `[OPT-12]` | **Mittel** | DX / CI | GitHub Actions CI (`pytest`, `ruff`, `bandit`, `pip-audit`, `tofu validate`, `trivy`) + `AGENTS.md` + Security-Tests | S–M | Hoch | Niedrig |

### Detailbeschreibungen der Optimierungen

- **`[OPT-01]` Sidecar-State statt `.mfdb`-Mutation:**
  - *Problem:* `cloud-worker/axiom_runner.py:80-96, 159-168` und `cloud_orchestrator.py:183-236` legen eigene Tabellen (`worker_stages`, `axiom_stages`) in `{case_id}.mfdb` an.
  - *Lösung:* In `LIVE` darf die `.mfdb` nur von Magnet AXIOM geschrieben und vom Runner höchstens **read-only** (`file:...?mode=ro`) per `PRAGMA quick_check` geprüft werden. Der Orchestrator speichert eigene Stage-Fortschritte strikt in einer separaten `orchestrator_state.json` / `.sqlite3` neben dem Case-Ordner.
  - *Betroffene Dateien:* `cloud-worker/axiom_runner.py`, `local-agent/local_agent/cloud_orchestrator.py`.

- **`[OPT-02]` Strikte Input-Validierung & Path-Containment:**
  - *Problem:* Ungeprüfte `case_id` / `evidence_filename` erlauben Path Traversal (`../`) und RDP-Zeilenumbruch-Injection.
  - *Lösung:* Zentraler Validator `validate_case_id()` (`^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$`) und `safe_join(base_dir, name)` mit `resolved.is_relative_to(base_dir.resolve())` in allen Modulen erzwingen.
  - *Betroffene Dateien:* `local-agent/local_agent/config.py`, `api.py`, `pipeline.py`, `examine_bridge.py`, `coc_ledger.py`, `quota_guard.py`.

- **`[OPT-03]` XSS-Fix, CSP & CSRF/Session-Token für lokale API:**
  - *Problem:* `.innerHTML` mit unescapten Daten in `web-dashboard/app.js`; lokale API ohne CSRF-/Origin-Prüfung.
  - *Lösung:* Alle dynamischen Felder über `textContent` / DOM-Builder rendern; strikte `Content-Security-Policy` setzen; FastAPI-Middleware für `Host` (`127.0.0.1:8740`) + `Origin`-Validierung + zufälliges `X-Axiom-Session-Token` (beim Start in `index.html` injiziert).
  - *Betroffene Dateien:* `web-dashboard/app.js`, `web-dashboard/index.html`, `local-agent/local_agent/api.py`.

- **`[OPT-04]` Pluggable AXIOM Engine Adapter:**
  - *Problem:* Feste CLI-Flags passen nicht universell auf alle Magnet AXIOM 10 / AXIOM Cyber / Magnet AUTOMATE Lizenz-Editionen.
  - *Lösung:* Abstrakte Schnittstelle `ForensicEngineAdapter` mit 3 Implementierungen: `DryRunMockAdapter`, `ConfigurableCliAdapter` (Flag-Template über `config/axiom_profiles.json` anpassbar) und `MagnetAutomateRestAdapter` (für Labore mit Magnet AUTOMATE API).
  - *Betroffene Dateien:* `cloud-worker/axiom_runner.py`, `local-agent/local_agent/cloud_orchestrator.py`, `config/`.

- **`[OPT-05]` Kein Klartext-Token in `.git/config`:**
  - *Problem:* `cloud-worker/bootstrap_worker.ps1:38-43` bettet `$DeployToken` in die Clone-URL ein.
  - *Lösung:* Nutzung von `git -c "http.extraHeader=AUTHORIZATION: basic $b64" clone ...` ohne Speicherung des Tokens in `.git/config`; alternativ `GIT_ASKPASS`-Wrapper mit sofortigem Löschen nach Clone/Pull.
  - *Betroffene Dateien:* `cloud-worker/bootstrap_worker.ps1`.

- **`[OPT-06]` OpenTofu- & MinIO-IaC-Produktionshärtung:**
  - *Problem:* `r6i.8xlarge` ohne lokales NVMe, WORM `GOVERNANCE`, fehlendes IMDSv2/IAM/KMS, unsichere MinIO-Defaults.
  - *Lösung:* Wechsel auf `r6id.8xlarge` (1×1.900 GB NVMe Instance Store) + Format-Script für `D:\AXIOM_Temp`; WORM-Modus per Variable (`default = "COMPLIANCE"` für `PRO_ENTERPRISE`) + `depends_on` + TLS-Only-Bucket-Policy; `metadata_options { http_tokens = "required" }`; dediziertes IAM Instance Profile (S3 + SSM) + KMS CMK; MinIO Compose mit zwingender `${VAR:?error}`-Prüfung und optionalem TLS-Mount.
  - *Betroffene Dateien:* `infra-iac/pro-enterprise-worm/main.tf`, `infra-iac/budget-spot-r2/main.tf`, `infra-iac/free-oss-minio-wol/docker-compose.yml`.

- **`[OPT-07]` Asynchroner Job-Executor + Echtzeit-SSE + `watchdog` aktivieren:**
  - *Problem:* `start_job()` blockiert HTTP; `watchdog` ist ungenutzt; `Pause Now` greift nicht in laufende Jobs ein.
  - *Lösung:* `JobManager` mit `ThreadPoolExecutor(max_workers=1)` (RAM-Disziplin!), kooperativem `threading.Event` für `Pause Now`, aktivem `watchdog.Observer` auf `staging_evidence/` (mit Datei-Stabilitätsprüfung gegen noch laufende Kopiervorgänge!) und SSE-Endpunkt `/api/events` für Echtzeit-Dashboard-Updates.
  - *Betroffene Dateien:* `local-agent/local_agent/api.py`, `pipeline.py`, `edge_ingestor.py`, `web-dashboard/app.js`.

- **`[OPT-08]` Worker-Watchdog IMDSv2, Daemon-Loop & Flush-Barrier:**
  - *Problem:* IMDSv1 scheitert auf modernen EC2-Instanzen; `shutdown /s /t 60` wartet nicht auf Checkpoint-Abschluss.
  - *Lösung:* IMDSv2-Token (`PUT /latest/api/token` mit `X-aws-ec2-metadata-ttl-seconds: 21600`); kontinuierlicher Daemon-Loop mit `Register-ScheduledTask` in `bootstrap_worker.ps1`; warten auf `checkpoint_complete.flag` (mit Fallback-Timeout bei 95s im Spot-2-Min-Fenster) vor `shutdown /s`.
  - *Betroffene Dateien:* `cloud-worker/quota_watchdog.py`, `cloud-worker/idle_shutdown_daemon.py`, `cloud-worker/bootstrap_worker.ps1`.

- **`[OPT-09]` Echte LIVE-Remote-Hash-Prüfung & Azure-Konfiguration:**
  - *Problem:* `edge_ingestor.py:244` fälscht `remote_sha256` im `LIVE`-Modus; `AZURE_BLOB` hat `<storage_account>`-Platzhalter.
  - *Lösung:* Nach Upload gezielt `rclone hashsum sha256` / S3 `HeadObject` (`ChecksumSHA256`) / AzCopy-Verifikation abfragen und real vergleichen; `AZURE_STORAGE_ACCOUNT` & SAS/Managed-Identity sauber in `.env.example` & `config.py` ergänzen.
  - *Betroffene Dateien:* `local-agent/local_agent/edge_ingestor.py`, `config.py`, `.env.example`.

- **`[OPT-10]` Concurrency-sicheres CoC-Ledger & O(1) Caching:**
  - *Problem:* Race Condition beim Hash-Chaining; teures O(N) `verify_chain()` bei jedem Dashboard-Aufruf.
  - *Lösung:* `isolation_level=None` + explizites `BEGIN IMMEDIATE` in `record()`; Cache für `(last_verified_id, last_verified_hash, ok)` sodass normale Dashboard-Polls O(1) sind und `verify_chain(full=True)` gezielt beim Start, Report-Export und CLI-Check läuft. Zudem Persistenz der Case-Historie aus `coc_ledger.sqlite3` bei Neustart.
  - *Betroffene Dateien:* `local-agent/local_agent/coc_ledger.py`, `pipeline.py`.

- **`[OPT-11]` Code-Hygiene, Atomics & Dependency-Bereinigung:**
  - *Problem:* 50 Zeilen Checkpoint-Duplikat (`cloud_orchestrator.py:321-438`), nicht-atomare Writes, 3 ungenutzte Pakete, fehlendes Lockfile.
  - *Lösung:* `_build_and_save_checkpoint()` extrahieren; `os.replace()` für `worker_cp` und `.env`; `AppSettings` auf `pydantic-settings` (`BaseSettings`) umstellen oder ungenutzte Pakete entfernen; `uv.lock` / `requirements.lock` einführen.
  - *Betroffene Dateien:* `local-agent/local_agent/cloud_orchestrator.py`, `config.py`, `pyproject.toml`, `requirements.txt`.

- **`[OPT-12]` CI/CD-Pipeline, Linting, IaC-Scanning & Negative Tests:**
  - *Problem:* Keine automatisierte Qualitätssicherung bei Commits/PRs.
  - *Lösung:* `.github/workflows/ci.yml` mit `pytest`, `ruff check`, `bandit`, `pip-audit`, `tofu validate`, `trivy config infra-iac/`; `AGENTS.md` für zukünftige Agent-Sessions; Security-Tests (Path Traversal, XSS, CSRF, Concurrent CoC Writes) + `CliRunner`-Tests.
  - *Betroffene Dateien:* `.github/workflows/ci.yml`, `AGENTS.md`, `tests/`.

---

## 4. Katalog: Externe & interne Ressourcen / Integrationen (`[INT-xx]`)

Alle folgenden Bibliotheken und Tools wurden per Primärquellen-Recherche auf Existenz, Lizenz, Reifegrad und Sicherheitsstatus verifiziert:

| ID | Ressource / Projekt | Quelle & Version | Lizenz & Risiko | Reifegrad | Integrations-Fit & Build-vs.-Integrate |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `[INT-01]` | **Rclone RC API** (`rclone rcd`) | [rclone.org/rc](https://rclone.org/rc/) (v1.68+) | **MIT** (unbedenklich) | Sehr hoch (Industriestandard) | **Integrate (statt stdout-Parsing):** Steuert Uploads/Pulls über lokales JSON-RPC (`127.0.0.1:5572`, `sync/copy`, `core/stats`, `core/bwlimit`, `operations/hashsum`) mit echtem Echtzeit-Fortschritt und Live-Drosselung für MinIO, R2, B2, S3 & Azure. |
| `[INT-02]` | **Trail of Bits `rfc3161-client`** | [github.com/trailofbits/rfc3161-client](https://github.com/trailofbits/rfc3161-client) (**zwingend `>= 1.0.3`**) | **Apache-2.0** (Achtung: `<= 1.0.2` hatte CVE-2025-52556 / GHSA-6qhv-4h7r-2g9m!) | Hoch (Rust/PyO3-basiert, Trail of Bits) | **Integrate:** Verankert den SHA-256-Chain-Head des `coc_ledger` bei einer externen RFC-3161-TSA (z. B. FreeTSA/DigiCert) → macht lokale Manipulation am SQLite-Ledger kryptografisch unmöglich. |
| `[INT-03]` | **AWS `boto3` + Systems Manager (SSM Run Command)** | [docs.aws.amazon.com/boto3](https://docs.aws.amazon.com/boto3/latest/reference/services/ssm/client/send_command.html) (`1.44+`) | **Apache-2.0** (unbedenklich) | Sehr hoch (Offizielles AWS SDK) | **Integrate:** Löst `BUDGET_FINOPS` & `PRO_ENTERPRISE` Live-Provisioning + **Zero-Inbound-Port** Remote-PowerShell-Ausführung (`AWS-RunPowerShellScript`) ohne offenes WinRM/SSH! |
| `[INT-04]` | **`pypsrp`** (PowerShell Remoting Protocol) | [github.com/jborean93/pypsrp](https://github.com/jborean93/pypsrp) (`>= 0.8.1`) | **MIT** (unbedenklich) | Hoch (Ansible-Windows-Standard) | **Integrate:** Saubere Python-Steuerung von `axiom_wrapper.ps1` und Remote-Shutdown auf LAN-WoL-Workstations (`FREE_OSS`) & Hetzner-Windows-Nodes (`CUSTOM_FLEX`) über WireGuard/SSH. |
| `[INT-05]` | **`hcloud` (Hetzner Cloud Python SDK)** + OpenTofu Provider | [github.com/hetznercloud/hcloud-python](https://github.com/hetznercloud/hcloud-python) & [OpenTofu Registry](https://search.opentofu.org/provider/hetznercloud/hcloud/latest) | **MIT** (unbedenklich) | Sehr hoch (Offiziell von Hetzner) | **Integrate:** Aktiviert echte Live-Provisionierung & Deallokation für `COMPUTE_BACKEND=hetzner_dedicated` im `CUSTOM_FLEX`-Profil. |
| `[INT-06]` | **`sse-starlette`** | [github.com/sysid/sse-starlette](https://github.com/sysid/sse-starlette) (`>= 2.3.3`) | **BSD-3-Clause** (unbedenklich) | Hoch (Standard für FastAPI SSE) | **Integrate (Drop-in):** Liefert W3C Server-Sent Events aus FastAPI direkt an `web-dashboard/app.js` für ruckelfreie Upload-/Stage-/Quota-Updates ohne Polling-Last. |
| `[INT-07]` | **`blake3`** (`blake3-py`) | [github.com/oconnor663/blake3-py](https://github.com/oconnor663/blake3-py) (`>= 1.0.0`) | **CC0-1.0 / Apache-2.0** (unbedenklich) | Sehr hoch (Rust + AVX2 SIMD) | **Integrate (Ergänzung):** 4–8× schnelleres Chunk-Hashing auf dem Terra 1776P (i7-8750H AVX2) für schnelle Resumable-Chunk-Diffs **zusätzlich** zu den gerichtsüblichen SHA-256/MD5-Hashes. |
| `[INT-08]` | **EWF-Metadaten-Extraktion: `ewfinfo` (CLI) vs. `fox-it/dissect`** | [github.com/libyal/libewf](https://github.com/libyal/libewf) (LGPL-3.0) / [github.com/fox-it/dissect](https://github.com/fox-it/dissect) (v3.21, **AGPL-3.0!**) | **Lizenz-Warnung:** `dissect` ist **AGPL-3.0** (Copyleft bei Netzwerk-Nutzung!), `libewf-python` ist LGPL-3.0 & schwer auf Windows zu bauen | Hoch (DFIR-Standards) | **Build-vs.-Integrate-Empfehlung:** Für automatische Extraktion der eingebetteten `.E01`-Akquisitions-Hashes & Case-Metadaten bevorzugt **`ewfinfo.exe` als optionalen Read-Only-Subprocess** nutzen (keine Copyleft-Verlinkung, kein C-Compiler auf Windows nötig). `dissect` nur bei reiner interner Eigennutzung als separates CLI-Pre-Triage-Plugin. |
| `[INT-09]` | **DevSecOps-Toolchain: `ruff` + `trivy` + `pip-audit`** | [astral-sh/ruff](https://github.com/astral-sh/ruff) (`0.17.x`, MIT), [aquasecurity/trivy](https://github.com/aquasecurity/trivy) (Apache-2.0), `pip-audit` (Apache-2.0) | **MIT / Apache-2.0** (unbedenklich) | Sehr hoch (Branchenstandard) | **Integrate (CI-only):** Millisekunden-Linting/Formatting für Python + vollständiges OpenTofu-Security-Scanning + Dependency-CVE-Prüfung (hätte z. B. IMDSv1 & `GOVERNANCE`-WORM automatisch gemeldet). |

---

## 5. Katalog: Erweiterungen & Entwicklungsfahrplan (`[FEAT-xx]`)

### Kategorie A — Kern-Erweiterungen (Must-Have für echten Produktivbetrieb)
- **`[FEAT-01]` Echte LIVE-Provider-Implementierungen (Compute + Remote Execution):** Konkrete Adapter für `AwsEc2SsmProvider` (`boto3` EC2 + SSM Run Command), `AzureComputeProvider` (`azure-mgmt-compute`), `HetznerProvider` (`hcloud`) und `LanWolPsrpProvider` (`send_wol_packet` + `pypsrp` + Remote-Sleep) mit einheitlichem `ComputeProvider`-Protokoll.
- **`[FEAT-02]` Automatischer Staging-Watcher mit Kopier-Stabilitätsprüfung:** Aktiver `watchdog`-Service auf `staging_evidence/`, der neue `.E01`/`.AFF4`/`.ufdr`/`.dd`-Container erst nach stabiler Dateigröße (z. B. 10s unverändert, um aktive Kopiervorgänge von Write-Blockern nicht vorzeitig zu hashen!) automatisch erkennt, optional `.E01`-Header-Metadaten ausliest und in die Queue einreiht.
- **`[FEAT-03]` Rclone-RC-basierter Transfer-Manager mit Live-Bandbreitenregler:** Integriert `[INT-01]` für echte Fortschrittsbalken, automatisches Resume abgebrochener Multi-GB-Transfers, dynamische Drosselung direkt im Dashboard (z. B. `50 Mbps` tagsüber / `Unlimited` nachts) und echte Remote-SHA-256-Prüfung.

### Kategorie B — High-Value-Features (Profi- & Gerichtsniveau)
- **`[FEAT-04]` Kryptografisches CoC-Anchoring (Ed25519 + RFC 3161 TSA) & PDF/A-Report:** Signiert jeden Case-Abschluss und jedes Pause/Resume-Event per lokalem Ed25519-Schlüssel + externem RFC-3161-Zeitstempel (`[INT-02]`) und exportiert zusätzlich einen druckfertigen PDF-Bericht mit verifizierbarem TSA-Token.
- **`[FEAT-05]` Multi-Case-Warteschlange & persistente Fall-Datenbank:** Ersetzt das flüchtige In-Memory-Dict `pipeline.cases` durch eine persistente SQLite-Job-Queue (`FIFO` + Prioritäten `URGENT` / `NORMAL`), sodass mehrere akquirierte Datenträger nacheinander abgearbeitet und bei Erreichen der Quota-Grenze sauber in der Queue gehalten werden.
- **`[FEAT-06]` Preflight-Readiness-Check ("Live Readiness Wizard"):** Ein-Klick-Diagnose im Dashboard pro Profil (`FREE_OSS`, `BUDGET_FINOPS`, `PRO_ENTERPRISE`, `CUSTOM_FLEX`), die prüft: `rclone`-Remote erreichbar? WireGuard/Tailscale-Tunnel aktiv? Cloud-Credentials gültig? Magnet-Lizenz erreichbar? Zeigt grüne/rote Ampeln, bevor `EXECUTION_MODE=LIVE` freigeschaltet wird.

### Kategorie C — Zukunftsweisende / Innovative Erweiterungen
- **`[FEAT-07]` Cloud-to-Cloud Direct Acquisition Orchestrator:** Dedizierter Dashboard-Workflow, der Cloud-Akquisitionen (Google Workspace/Takeout/Search Warrant Returns, Microsoft 365, iCloud) direkt auf dem High-Bandwidth-Worker-Backbone anstößt, ohne dass Gigabyte an Cloud-Daten jemals die lokale Leitung des Terra 1776P belasten.
- **`[FEAT-08]` FinOps Real-Time Cost Reconciliation & Spot-Price Advisor:** Fragt vor dem Start von `BUDGET_FINOPS` live die aktuellen AWS/Azure Spot-Preise & Unterbrechungswahrscheinlichkeiten (`eu-central-1` / `germanywestcentral`) ab und empfiehlt automatisch den günstigsten stabilen Instanztyp (z. B. `r6id.2xlarge` vs. `r6a.2xlarge`) innerhalb von `BUDGET_CAP_EUR`.

### Priorisierte Impact-vs.-Effort-Matrix

| | **Geringer Aufwand (S)** | **Mittlerer Aufwand (M)** | **Hoher Aufwand (L)** |
| :--- | :--- | :--- | :--- |
| **Sehr hoher Impact** | `[OPT-01]`, `[OPT-02]`, `[OPT-03]`, `[OPT-05]`, `[OPT-10]` | `[OPT-04]`, `[OPT-06]`, `[OPT-07]`, `[OPT-08]`, `[OPT-09]`, `[FEAT-06]` | `[FEAT-01]`, `[FEAT-03]` |
| **Hoher Impact** | `[OPT-11]`, `[OPT-12]` | `[FEAT-02]`, `[FEAT-04]`, `[FEAT-05]` | `[FEAT-07]` |
| **Mittlerer Impact** | `[INT-07]` (BLAKE3), UI-A11y/Toasts | `[FEAT-08]` | — |

### Stufenweiser Entwicklungsfahrplan (inkl. Abhängigkeiten)

```mermaid
flowchart LR
    S1["Stufe 1: Stabilisierung, Security & Quick Wins\nOPT-01, OPT-02, OPT-03, OPT-05, OPT-06, OPT-10, OPT-11, OPT-12"]
    S2["Stufe 2: Kern-Ausbau & LIVE-Integrationen\nOPT-04, OPT-07, OPT-08, OPT-09, FEAT-01, FEAT-02, FEAT-03, FEAT-06\n(INT-01, INT-03, INT-04, INT-05, INT-06)"]
    S3["Stufe 3: Gerichtsfeste Skalierung & Innovation\nFEAT-04, FEAT-05, FEAT-07, FEAT-08\n(INT-02, INT-07, INT-08)"]

    S1 -->|"Voraussetzung: Sichere API, sauberes .mfdb & CI"| S2
    S2 -->|"Voraussetzung: Async Queue & echte LIVE-Provider"| S3
```

1. **Stufe 1 — Stabilisierung, Sicherheit & Quick Wins:** Behebt sämtliche `Kritisch`- und `Hoch`-Befunde aus dem Audit (Sidecar statt `.mfdb`-Mutation, Path-Traversal- & XSS-Fixes, CSRF-Token, GitHub-Token-Schutz, OpenTofu-Korrekturen inkl. `r6id.8xlarge` & WORM `COMPLIANCE`, CoC-Lock + O(1) Caching, CI/CD-Pipeline + Security-Tests).
2. **Stufe 2 — Kern-Ausbau & Effizienz-Integrationen:** Macht das System **vollständig `LIVE`-fähig** (Async Background Job Manager + `sse-starlette` Live-UI, aktiver `watchdog`-Staging-Watcher, Pluggable AXIOM Engine Adapter, Rclone RC API mit echter Remote-SHA-256-Prüfung, echte `boto3`/SSM-, `pypsrp`- & `hcloud`-Provider, Worker-IMDSv2-Daemon + Preflight-Readiness-Wizard).
3. **Stufe 3 — Skalierung, Automatisierung & Innovation:** Hebt die Suite auf Enterprise-Labor-Niveau (RFC-3161-TSA- & Ed25519-Signierung für `coc-ledger`, persistente Multi-Case-Queue, Cloud-to-Cloud Direct Acquisition Workflow, Live Spot-Price Advisor).

---

## 6. Konkrete Entscheidungsoptionen für unseren nächsten Schritt

Ich habe dir **3 fertige Umsetzungspakete** geschnürt – oder du kombinierst einzelne IDs völlig frei:

### Paket 1: Fokus Sicherheit, Forensik-Integrität & Quick Wins *(empfohlene Basis)*
- **Enthält:** `[OPT-01]`, `[OPT-02]`, `[OPT-03]`, `[OPT-05]`, `[OPT-06]`, `[OPT-10]`, `[OPT-11]`, `[OPT-12]` + `[INT-09]`
- **Ergebnis:** Alle kritischen und hohen Sicherheits-, Forensik- (`.mfdb`-Schutz) und IaC-Fehler (`r6id.8xlarge`, WORM `COMPLIANCE`, IMDSv2) sind behoben; GitHub Actions CI + Security-Tests laufen grün; das Repository ist absolut revisionssicher.

### Paket 2: Ausgewogener Produkt-Ausbau *(empfohlen für baldigen `LIVE`-Betrieb)*
- **Enthält:** Alles aus **Paket 1** + `[OPT-04]`, `[OPT-07]`, `[OPT-08]`, `[OPT-09]`, `[FEAT-01]`, `[FEAT-02]`, `[FEAT-03]`, `[FEAT-06]` + `[INT-01]`, `[INT-03]`, `[INT-04]`, `[INT-05]`, `[INT-06]`
- **Ergebnis:** Vollständig asynchrones, nicht-blockierendes Echtzeit-Dashboard (SSE), automatischer `watchdog`-Staging-Watcher, echte LIVE-Adapter für AWS (EC2+SSM), LAN-WoL (`pypsrp`), Hetzner (`hcloud`) & Rclone RC API + Live-Readiness-Ampelcheck pro Profil.

### Paket 3: Maximaler Forensik-, Compliance- & Innovationssprung *(Enterprise-Endausbau)*
- **Enthält:** Alles aus **Paket 2** + `[FEAT-04]`, `[FEAT-05]`, `[FEAT-07]`, `[FEAT-08]` + `[INT-02]` (`rfc3161-client >= 1.0.3`), `[INT-07]` (`blake3`), `[INT-08]` (`ewfinfo` Subprocess)
- **Ergebnis:** Zusätzlich externe RFC-3161-Zeitstempel-Verankerung für das Chain-of-Custody-Ledger, persistente Multi-Case-Queue, direkte Cloud-to-Cloud-Akquisitionssteuerung und Live-Spot-Preis-Optimierung.

---

### Freie ID-Checkliste zum individuellen Kombinieren

- **Optimierungen:** `[OPT-01]` `[OPT-02]` `[OPT-03]` `[OPT-04]` `[OPT-05]` `[OPT-06]` `[OPT-07]` `[OPT-08]` `[OPT-09]` `[OPT-10]` `[OPT-11]` `[OPT-12]`
- **Integrationen:** `[INT-01]` `[INT-02]` `[INT-03]` `[INT-04]` `[INT-05]` `[INT-06]` `[INT-07]` `[INT-08]` `[INT-09]`
- **Features:** `[FEAT-01]` `[FEAT-02]` `[FEAT-03]` `[FEAT-04]` `[FEAT-05]` `[FEAT-06]` `[FEAT-07]` `[FEAT-08]`
