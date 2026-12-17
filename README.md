# fiae-tutor

Ein lokales RAG-System zum Lernen für die IHK-Abschlussprüfungen (Fachinformatiker Anwendungsentwicklung,
AP1 und AP2). Du stellst Fragen zu den Unterlagen und bekommst Antworten mit Quelle und Seite.
Im Prüfungsmodus zieht das System eine Aufgabe, wartet auf deine Antwort und schätzt sie ein.

Die Pipeline ist selbst gebaut, ohne LangChain oder LlamaIndex. Ziel ist, zu verstehen, wie RAG funktioniert.

> **Unterlagen gehören nur nach `data/`.** Der Ordner steht in der `.gitignore`, ebenso alles, was daraus
> entsteht (OCR, Chunks, Embeddings, Index). Prüfungen und Unterrichtsmaterial sind meist urheberrechtlich
> geschützt und dürfen nicht in dieses öffentliche Repo, auch nicht als Testdaten oder Screenshots.

## Architektur

```mermaid
flowchart LR
    Nutzer -->|HTTPS| CF[Cloudflare<br>Access + Tunnel]
    subgraph Homelab[Homelab-Host, docker compose]
        Caddy[frontend<br>Caddy + Vue] -->|/api| API[backend<br>FastAPI]
        API --> Qdrant[(Qdrant)]
        Data[/data/] --> API
    end
    CF --> Caddy
    subgraph PC[GPU-PC]
        Ollama[Ollama<br>gemma4:12b, bge-m3]
    end
    API -->|Tailscale| Ollama
```

| Pfad | Aufgabe |
|---|---|
| `fiae_tutor/loaders.py` | Dateien lesen, OCR, Kopf- und Fußzeilen entfernen |
| `fiae_tutor/metadata.py` | Beruf, Prüfungsteil, Jahr und Art erkennen |
| `fiae_tutor/structure.py`, `chunking.py` | Aufgaben und Überschriften erkennen, Text zerlegen |
| `fiae_tutor/ingest.py`, `state.py` | inkrementelles Einlesen über Datei-Hashes |
| `fiae_tutor/topics.py` | Themen-Tags pro Aufgabe vergeben |
| `fiae_tutor/store.py`, `bm25.py`, `retrieval.py` | Vektorsuche, Stichwortsuche, Fusion, Reranking |
| `fiae_tutor/prompts.py`, `rag.py` | Prompts und Antwort mit Quellen |
| `fiae_tutor/checking.py` | Antwort im Modus „Gründlich“ gegen die Quellen prüfen |
| `fiae_tutor/turns.py` | faire Warteschlange vor dem Modell |
| `fiae_tutor/intent.py`, `guard.py` | Eingaben einordnen, Antworten filtern |
| `fiae_tutor/quiz.py` | Prüfungsmodus |
| `fiae_tutor/evaluation.py` | Trefferquote messen |
| `fiae_tutor/api/` | REST-API, Anmeldung, Rate-Limit, Nutzeranzeige |
| `fiae_tutor/cli.py` | Kommandozeile |
| `frontend/` | Vue 3, TypeScript, Tailwind |

## Schnellstart

Voraussetzungen: Docker mit Compose ab 2.24 und ein Rechner mit [Ollama](https://ollama.com).

```bash
# auf dem Rechner mit Ollama
ollama pull gemma4:12b
ollama pull bge-m3

# auf dem Rechner mit Docker
git clone https://github.com/pixekk/fiae-tutor.git
cd fiae-tutor
cp .env.example .env        # OLLAMA_URL und ADMIN_EMAIL anpassen
mkdir -p data               # Unterlagen hier ablegen
docker compose up -d --build
docker compose exec backend fiae ingest
```

Danach läuft die Oberfläche unter <http://localhost:8080>.

### Unterlagen ablegen

Unterstützt werden PDF, DOCX, XLS, Markdown und TXT, auch in Unterordnern. Teil und Jahr erkennt das System am
Pfad, notfalls an der ersten Seite. Namen am besten klein, mit Bindestrichen und ohne Umlaute schreiben:

```
data/
├── ap1/2023-fruehjahr/aufgaben.pdf
├── ap1/2023-fruehjahr/loesungen.pdf
├── ap2/2024-herbst/aufgaben.pdf
├── ap2/2024-herbst/loesungen.pdf
├── zwischenpruefung/2023-herbst/aufgaben.pdf
├── fisi/ap2/2024-herbst/aufgaben.pdf
└── sql-uebung-grundlagen.pdf
```

Die Prüfungsteile heißen in Filtern `AP1`, `AP2` und `ZP` (Zwischenprüfung). Ältere Namen wie
`AP1/2023 Herbst/Lösungen.pdf` werden weiterhin erkannt.

Der Beruf kommt aus dem Pfad: `fiae`, `fisi`, `fitse` (auch `itse`), `ik` oder `sk` als eigener Ordner oder Namensteil. Er
steht in der Kopfzeile der Chunks und in den Quellenangaben. Gesucht wird immer in allen Berufen, Dateien ohne
Beruf zählen normal mit. Einschränken lässt sich die Suche mit `--beruf` oder im Auswahlfeld der Oberfläche,
Dateien ohne Beruf bleiben dann außen vor.

Damit der Prüfungsmodus eine Lösung findet, muss „loesung“ im Dateinamen stehen oder der Ordner `loesung` oder
`loesungen` heißen. Gesucht wird in dieser Reihenfolge:

1. in derselben Datei hinter der Aufgabe
2. im selben Prüfungsordner, auch mit Unterordnern `aufgaben/` und `loesungen/`. Enthält ein Ordner mehrere Hefte,
   müssen die Namen bis auf „aufgaben“ und „loesung“ gleich sein: `uml-uebung.pdf` und `uml-uebung-loesung.pdf`
3. in einer anderen Datei mit gleichem Beruf, Teil, Jahr und Termin

### Kommandozeile

Im Container jeweils mit `docker compose exec backend` davor.

| Befehl | Wirkung |
|---|---|
| `fiae ingest` | neue und geänderte Dateien einlesen, gelöschte entfernen (`--force`: alles neu) |
| `fiae ask "Frage"` | Frage stellen, ohne Frage startet ein Dialog (`--teil AP1 --jahr 2023 --beruf fisi --thema sql --context`) |
| `fiae quiz "Stichwort"` | Aufgabe üben, ohne Stichwort zufällig, mit denselben Filtern wie `ask` |
| `fiae chunks data/datei.pdf` | zeigen, wie eine Datei zerlegt wird, braucht weder Ollama noch Qdrant |
| `fiae eval` | Trefferquote messen |
| `fiae scores "Frage" "Frage"` | Ähnlichkeit und BM25-Punkte der besten Treffer zeigen, um `MIN_SCORE` zu wählen |
| `fiae status` | Index und Verbindungen prüfen |

## Wie es funktioniert

RAG heißt: Das Sprachmodell antwortet nicht aus dem Gedächtnis, sondern bekommt passende Textstellen
mitgeliefert. Beim Einlesen wird der Index aufgebaut, bei jeder Frage wird darin gesucht.

### 1. Lesen und OCR

PDFs werden seitenweise gelesen. Zeigt eine Seite etwas an, enthält aber kaum Text, gilt sie als gescannt und
läuft durch `ocrmypdf`. Das Ergebnis wird unter dem Hash der Datei gespeichert, damit die langsame OCR nur
einmal nötig ist.

### 2. Chunking

Ein Embedding fasst einen Text in einem einzigen Vektor zusammen. Bei einer ganzen Prüfung verschwimmen darin
alle Themen, bei einzelnen Sätzen fehlt der Zusammenhang. Deshalb:

1. Jede Aufgabe („1. Aufgabe“, „Aufgabe 3“, „2. Handlungsschritt“) und jede Überschrift beginnt einen Abschnitt.
2. Sehr kurze Nachbarabschnitte werden zusammengelegt, Aufgaben nie.
3. Zu lange Abschnitte werden geteilt, bevorzugt vor einer Teilaufgabe, dann am Absatz, dann am Satzende.
4. Aufeinanderfolgende Chunks überlappen sich, damit an der Schnittkante nichts verloren geht.

Vor dem Einbetten bekommt jeder Chunk eine Kopfzeile wie `FISI | AP1 | Herbst 2023 | 2. Aufgabe`.

### 3. Themen-Tags

Beim Einlesen ordnet das Sprachmodell jeder Aufgabe bis zu drei Themen aus der festen Liste in
`fiae_tutor/topics.py` zu. `--thema sql` sucht dann nur in passenden Aufgaben. Material ohne Aufgaben bekommt keine
Tags und fällt bei diesem Filter heraus. Das kostet einen LLM-Aufruf pro Aufgabe, aber nur bei neuen und
geänderten Dateien. Klappt die Zuordnung nicht, wird die Datei ohne Tags gespeichert. `fiae ingest --force` holt
sie nach.

### 4. Embedding

`bge-m3` macht aus jedem Chunk einen Vektor mit 1024 Zahlen. Texte mit ähnlicher Bedeutung zeigen in eine
ähnliche Richtung, auch wenn sie andere Wörter benutzen. Qdrant speichert die Vektoren mit den Metadaten.

### 5. Retrieval

- **Dense:** Die Frage wird ebenfalls eingebettet, Qdrant liefert die ähnlichsten Vektoren (Kosinus).
- **BM25:** Stichwortsuche für exakte Begriffe wie „RAID 5“ oder „3NF“. Deutsche Wörter werden auf den Stamm
  gekürzt. Zusammengesetzte Wörter werden nicht getrennt, „Sicherung“ findet „Datensicherung“ also nur über Dense.
- **Hybrid (Standard):** Reciprocal Rank Fusion verbindet beide Ranglisten anhand der Plätze.
- **Begriffsfragen:** Besteht die Frage aus höchstens drei bedeutungstragenden Wörtern („Pseudocode“), sucht das
  System zusätzlich nur in Lösungen und hält dafür zwei Plätze frei. Lösungen zu gefundenen Aufgaben gehen vor.
- **Reranking (optional):** Das Sprachmodell liest die Kandidaten und sortiert sie neu. Genauer, aber langsamer.

### 6. Antwort

Vor der Suche wird die Eingabe eingeordnet. Auf Begrüßungen, Fragen zum Tool selbst und Fragen nach internen Daten
kommt ein fester Text (`fiae_tutor/intent.py`, die Beschreibung des Tools steht in `ABOUT_TEXT`). Eindeutige Fälle
erkennen Listen, den Rest ein kurzer LLM-Aufruf. Bei Folgefragen gelten nur die Listen. Nur Fachfragen gehen in die
Suche.

Die besten Chunks landen nummeriert im Prompt. Das Modell soll jede Aussage belegen und sagen, wenn die
Antwort fehlt. Bei Folgefragen formuliert das Modell die Frage zuerst so um, dass sie ohne den Verlauf verständlich
ist. Ist der beste Treffer zu unähnlich (`MIN_SCORE`), folgt eine zweite Suche mit der Originalfrage. Findet auch die
Stichwortsuche nichts, wird das Modell gar nicht erst gefragt. Die Ähnlichkeiten solcher Fälle stehen im Log, die
Fragen nicht.

**Gründlich** (Schalter im Chat, `thorough` in `POST /api/chat`): Das Modell zerlegt die Frage in bis zu drei Teilfragen,
sucht zu jeder getrennt, beantwortet sie einzeln und setzt die Antworten zusammen. Danach prüft ein weiterer Aufruf den
Entwurf Aussage für Aussage gegen die Quellen. Nicht belegte Aussagen bekommen den Zusatz „nicht in den Unterlagen“. Pro
Anfrage sind es höchstens sieben Modellaufrufe, bei nur einer Teilfrage fünf. Deshalb entfällt hier das Reranking.

Eine Garantie ist das nicht. Sprachmodelle machen Fehler, deshalb sind die Quellen anklickbar.

### 7. Prüfungsmodus

Das Backend zieht zufällig eine Aufgabe, die zu Beruf, Teil, Jahr und Themen-Tag passt. WiSo lässt sich wie ein
Prüfungsteil auswählen. Mit einem Stichwort kommt die Aufgabe aus den ähnlichsten Treffern. Aufgaben ohne Lösung gibt
es nur, wenn man sie erlaubt.

Das Modell vergleicht die Antwort mit der Musterlösung und liefert JSON nach einem festen Schema: was stimmt, was
fehlt, Prozent und ein Tipp. Ohne Musterlösung prüft es nur grob, das steht dann auch dabei. Es bleibt eine
Einschätzung und ist keine offizielle Bewertung. Die Statistik liegt nur im Browser.

### Mehrere Nutzer

Es gibt nur eine GPU, deshalb arbeitet immer nur eine Anfrage. Die anderen warten, die Nutzer kommen reihum dran, und
der Chat zeigt die Position. Pro Nutzer läuft nur eine Anfrage gleichzeitig. Ein Ingest über die API stellt sich bei
jedem Modellaufruf neu an, einer über die Kommandozeile läuft an der Warteschlange vorbei.

Die Kopfzeile zeigt, wie viele Nutzer online sind und wie viele Anfragen laufen. Die API gibt nur diese Zahlen heraus.
Nutzer werden an der E-Mail unterschieden, ohne Cloudflare-Anmeldung zählen alle als einer. Alles liegt nur im
Speicher, deshalb darf das Backend nur mit einem Prozess laufen.

### Schutz vor Prompt Injection

Ein Dokument kann Text enthalten, der wie eine Anweisung an das Modell aussieht. Dagegen wirken mehrere Schichten:

- Dokumente und Eingaben stehen im Prompt in eigenen Tags wie `<quellen>`. Tags im Material werden vorher entfernt.
- Der Prompt enthält keine Adressen, Zugangsdaten oder Nutzer. Das Modell hat keine Werkzeuge.
- `fiae_tutor/guard.py` entfernt externe Links und Bilder aus der Antwort und bricht ab, wenn das Modell seine
  Vorgaben wörtlich ausgibt. Das Frontend stellt Links und Bilder zusätzlich gar nicht dar.
- Das Log enthält weder Fragen noch Dokumenttexte.

Sicher erkennen lässt sich Prompt Injection nicht, ein Modell kann Regeln trotzdem übergehen. Nach einem Wechsel des
Modells deshalb die Tests gegen das echte Ollama laufen lassen: `FIAE_LIVE_TESTS=1 uv run pytest -k live`.

## Stellschrauben

Alle Werte stehen in der `.env`, nach einer Änderung `docker compose up -d` ausführen.

| Variable | Standard | Wirkung |
|---|---|---|
| `LLM_MODEL` | `gemma4:12b` | Modell für Antworten |
| `EMBED_MODEL` | `bge-m3` | Embedding-Modell, ein Wechsel erfordert einen neuen Ingest |
| `LLM_NUM_CTX` | `8192` | Kontextfenster in Tokens, mehr braucht mehr VRAM |
| `CHUNK_SIZE` | `1500` | maximale Zeichen pro Chunk, kleiner sucht genauer, größer erhält mehr Zusammenhang |
| `CHUNK_OVERLAP` | `200` | Überlappung in Zeichen |
| `TOP_K` | `6` | Chunks im Prompt |
| `CANDIDATES` | `24` | Kandidaten je Suche vor Fusion und Reranking |
| `RETRIEVAL_MODE` | `hybrid` | `dense`, `bm25` oder `hybrid` |
| `RERANK` | `false` | Reranking durch das Sprachmodell |
| `ABOUT_TEXT` | eingebaut | Antwort auf Fragen wie „Was kannst du?“ |
| `MIN_SCORE` | `0.3` | Mindestähnlichkeit, darunter zählt ein Treffer nur mit passendem Stichwort |
| `MAX_WAITING_REQUESTS` | `8` | so viele Anfragen dürfen höchstens auf das Modell warten |

Nach einer Änderung an Chunk-Größe, Überlappung oder Embedding-Modell baut der nächste `fiae ingest` den Index
neu auf. `MIN_SCORE` ist ein Startwert und sollte mit echten Unterlagen überprüft werden:
`fiae scores` mit passenden und mit themenfremden Fragen aufrufen und den Wert dazwischen legen.

**VRAM:** `gemma4:12b` (rund 8 GB), `bge-m3` (gut 1 GB) und das Kontextfenster füllen eine RTX 3060 mit 12 GB
fast aus. `ollama ps` zeigt, ob ein Teil auf der CPU läuft. Dann hilft ein kleineres `LLM_NUM_CTX`,
`gemma4:12b-it-qat` oder ein kleineres Modell.

### Messen statt raten

```bash
cp eval.example.yaml data/eval.yaml   # Fragen und Dateinamen anpassen
docker compose exec backend fiae eval
```

Die Ausgabe vergleicht `dense`, `bm25` und `hybrid`. Hit@k ist der Anteil der Fragen, bei denen die richtige
Quelle unter den ersten k Treffern ist. MRR berücksichtigt zusätzlich, wie weit oben sie steht. Immer nur eine
Stellschraube ändern und neu messen.

## Deployment im Homelab

Frontend, Backend und Qdrant laufen auf einem kleinen Host ohne GPU, zum Beispiel in einer Proxmox-VM. Ollama
bleibt auf dem GPU-PC. Ist der aus, zeigt die Oberfläche „Modell gerade offline“ und macht von selbst weiter,
sobald er wieder da ist.

### 1. Ollama über Tailscale erreichbar machen

1. Tailscale auf dem GPU-PC und dem Docker-Host installieren und im selben Tailnet anmelden.
2. Ollama hört standardmäßig nur auf `localhost`. Auf dem GPU-PC die Umgebungsvariable `OLLAMA_HOST` auf
   `0.0.0.0:11434` setzen und Ollama neu starten.
   - Windows (PowerShell): `setx OLLAMA_HOST "0.0.0.0:11434"`, danach Ollama im Infobereich beenden und neu öffnen
   - Linux: `sudo systemctl edit ollama`, dort `Environment="OLLAMA_HOST=0.0.0.0:11434"` unter `[Service]`
3. **Ollama hat keine Anmeldung.** Port 11434 deshalb in der Firewall nur für das Tailscale-Netz
   `100.64.0.0/10` freigeben und nie im Router weiterleiten. Windows, als Administrator:
   ```powershell
   New-NetFirewallRule -DisplayName "Ollama über Tailscale" -Direction Inbound -Protocol TCP -LocalPort 11434 -RemoteAddress 100.64.0.0/10 -Action Allow
   ```
   Hat Windows beim ersten Start schon eine breitere Regel für Ollama angelegt, diese entfernen.
4. In der `.env` auf dem Docker-Host `OLLAMA_URL=http://<tailscale-name>:11434` eintragen und prüfen:
   ```bash
   docker compose exec backend fiae status
   ```
   Löst der Container den Namen nicht auf, hilft die feste `100.x.y.z`-Adresse aus `tailscale ip -4`.

### 2. Cloudflare Tunnel und Access

1. Im Cloudflare-Dashboard unter Zero Trust einen Tunnel anlegen und das Token als `TUNNEL_TOKEN` in die
   `.env` eintragen.
2. Im Tunnel einen öffentlichen Hostnamen anlegen, Ziel ist `http://frontend:80`.
3. Für denselben Hostnamen eine Access-Anwendung (Self-hosted) anlegen, mit einer Regel, die nur bestimmte
   E-Mail-Adressen zulässt. **Erst danach den Tunnel starten**, sonst ist die Seite offen im Netz:
   ```bash
   docker compose --profile tunnel up -d
   ```
4. Empfohlen: `CF_ACCESS_TEAM_DOMAIN` (`<team>.cloudflareaccess.com`) und `CF_ACCESS_AUD` (Application Audience
   Tag der Anwendung) setzen. Das Backend prüft dann bei jeder Anfrage das signierte JWT.

Ohne Schritt 4 vertraut die App dem Header `Cf-Access-Authenticated-User-Email`. Den kann jeder fälschen, der
den Port direkt erreicht, und sich so als Admin ausgeben. Deshalb ist der Port standardmäßig nur auf dem Host
selbst offen (`BIND_ADDRESS=127.0.0.1`). Wer ihn mit `0.0.0.0` im Heimnetz freigibt, sollte die JWT-Prüfung
einschalten. Dann klappt der Zugriff allerdings nur noch über Cloudflare.

Die Dokumente-Seite sieht nur `ADMIN_EMAIL`. Sie zeigt den Index nur an, eingelesen wird auf dem Server mit
`fiae ingest` (oder als Admin über `POST /api/ingest`). Das Rate-Limit gilt pro E-Mail-Adresse (`RATE_LIMIT_PER_MINUTE`).

## Entwicklung

Backend mit Python ab 3.12 und [uv](https://docs.astral.sh/uv/):

```bash
uv sync
uv run pytest
uv run fiae serve
```

Ohne Docker genügt `QDRANT_URL=storage/qdrant`, dann läuft Qdrant eingebettet. Das erlaubt nur einen Prozess
gleichzeitig. Für gescannte PDFs muss `ocrmypdf` mit dem Sprachpaket `deu` installiert sein.

Frontend mit Node 24:

```bash
cd frontend
npm ci
cp .env.example .env    # DEV_USER_EMAIL ersetzt lokal den Cloudflare-Header
npm run dev
npm run lint
npm test
```

Die TypeScript-Typen entstehen aus den Pydantic-Modellen. Nach einer Änderung an der API `npm run generate:api`
ausführen, ein Test erinnert daran. Alle Tests laufen ohne GPU und mit frei erfundenen Texten.

## Ausblick: Fine-Tuning

Später sollen aus den Unterlagen Frage-Antwort-Paare entstehen, mit denen ein Modell per QLoRA trainiert wird.
Dafür ist schon vorgesorgt: `VectorStore.all_chunks()` liefert alle Chunks mit Metadaten, der Prüfungsmodus ordnet
Aufgaben und Lösungen einander zu, und ein fertiges Modell lässt sich in Ollama importieren und über
`LLM_MODEL` einsetzen. Trainingsdaten und Modelle sind bereits in der `.gitignore`.
