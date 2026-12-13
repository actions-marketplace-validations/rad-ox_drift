# Guida Pratica a DRIFT Assurance

[English](GUIDE.md) · **Italiano**

<p align="center">
  <img src="../assets/workflow.svg" alt="DRIFT Verification Loop" width="100%" />
</p>

DRIFT Assurance (`rad-ox/drift`) mantiene un contratto di comportamento per ogni slice in
`.drift/contracts/<id>.toml`. L'owner umano approva una versione specifica del
contratto con sigilli separati per comportamento e assurance (`dr2b:` / `dr2a:`), e il gate di rilascio è **verde** (`green`) solo
quando i test eseguiti esattamente contro quella versione passano. Qualsiasi
modifica alle regole o agli esiti attesi del contratto rende l'approvazione
obsoleta (`stale`; spostare i percorsi `bind.code` non invalida il
digest comportamentale durante i refactoring interni, pertanto proteggi
`.drift/**` con `CODEOWNERS` e commit firmati su GitHub così ogni modifica a
`[approval]` o `[bind]` richiede revisione autenticata in PR), e
un'esecuzione di test precedente non può mai dimostrare un contratto più
recente.

Prima di iniziare, installa DRIFT seguendo **[INSTALL.it.md](INSTALL.it.md)** ([English](INSTALL.md)).

Tutti i contratti, i profili e le configurazioni dichiarano lo schema **`0.3`** (`drift = "0.3"`), che identifica la versione dello schema e non il numero di release della CLI.

> **Da non confondere con Drift di Pact:** Pact ha annunciato il suo [strumento per rilevare il drift delle API del provider il 22 maggio 2026](https://docs.pact.io/blog/2026/05/22/pact-open-source-update-may-2026). `drift pact` è l'equalizzatore contrattuale bilaterale interno di DRIFT Assurance (`drift.pact-lock/1`); lo scaffolding OpenAPI genera bozze di contratti `0.3` da far approvare all'owner, non monitora passivamente il drift delle API.

---

## Concetti Chiave in 2 Minuti

| Concetto | File / Artefatto | Ruolo |
|---|---|---|
| **Area** | `.drift/config.toml` | Configurazione radice dell'area: nome, policy opzionale ed elenco degli approvatori autorizzati. |
| **Profilo** | `.drift/profiles/<name>@<ver>.toml` | Dichiara input/precondizioni tipizzati (`[schema.when]`) ed esiti (`[schema.then]`). |
| **Contratto** | `.drift/contracts/<slice>.toml` | Descrive il comportamento atteso di una slice: `[scope]`, `[cases.<id>]` e `[decisions.<id>]`. |
| **Approvazione** | `[approval]` (`behavior_ref = "dr2b:..."`, `assurance_ref = "dr2a:..."`) | Sigilli separati dell'owner; una modifica rende `stale` la relativa approvazione (`DR-E601`). |
| **Vista Risolta** | `<slice>.json` | JSON canonico esportato da `drift show --as json` e letto a runtime dai bridge di test. |
| **Evento di Prova** | `events.jsonl` + `.meta.json` | Emesso dai test runner (JUnit / Scala MUnit, Node.js, Python, Rust o V) quando i test vincolati vengono eseguiti. |
| **Gate** | `drift gate` | Verifica che configurazione e contratti siano approvati e che ogni caso, budget, ricevuta di sicurezza e prova formale abbia una prova valida e corrente. |

---

## Adottare DRIFT per Livelli Progressivi

Ogni livello porta valore immediato da solo: puoi fermarti al livello adatto al
tuo progetto o arrivare fino alla mutation analysis e alle attestazioni di
rilascio.

| Livello | Cosa aggiungi | Cosa ottieni | Edizione |
|---|---|---|---|
| **Livello 0** | `.drift/config.toml` + profili + contratti | Contratti per slice approvati dall'owner (inclusi vincoli relazionali `then`, `[invariants]`, frame `writes`, budget, guardie e obblighi formali in `[assurance]`) che diventano `stale` ad ogni modifica non approvata | **Free** |
| **Livello 1** | Test vincolati (`@DriftCase` / `Drift.expect`, `runDriftCase`, `run_drift_case`) | Un gate **verde** solo quando test reali (Java, Scala, JS/TS, Python, Rust o V) passano contro la versione approvata | **Free** |
| **Livello 2** | Selezione incrementale (`drift select`), `@recall`, scaffolding OpenAPI/AsyncAPI e da tracce | Esecuzione dei soli test e budget impattati, riuso sicuro delle prove tramite snapshot e generazione di contratti da specifiche o tracce runtime | **Pro** |
| **Livello 3** | `[policy]` (`core@1`) + `drift mutants` + `sweep --flow` + `gate --attest` (`--ssh-sign`) | Approvatori certificati, soglia minima `verified` o `killed`, audit architetturali FSM/Saga/sicurezza e bundle di attestazione CI firmati OpenSSH | **Enterprise** |

---

## Livello 0: Contratti, Decision Card e Approvazione dell'Owner

### 1. Inizializza un'Area

Per un nuovo progetto, [`drift start <owner>`](cli.md#drift-start) crea l'area `.drift` con un profilo incluso e un contratto in bozza. Per questo esempio HTTP, esegui `drift start alice . --profile http-json@1`. Sostituisci i valori `todo` nella bozza prima dell'approvazione del proprietario.

In alternativa, inizializza solo la configurazione dell'area. Di default usa `proof = "verified"` con osservazioni e blocco dell'erosione attivi; passa `--bound` per iniziare con shadow/JUnit oppure esegui `drift explain policy` per vedere tutte le opzioni:

```bash
drift init alice .                # oppure: drift init alice . --bound
drift approve .drift/config.toml --by alice
```

Per acquisire facoltativamente tracce solo in locale, vedi [`drift record`](cli.md#drift-record) (non usarlo in CI). Per l'ispezione sperimentale in sola lettura tramite agenti, vedi [`drift mcp`](cli.md#drift-mcp). Per caricare in CI la policy protetta del commit di base, vedi il [workflow GitHub Actions](workflows/github-actions.md#standalone-verifier-companions).

### 2. Crea lo Scaffold di una Slice

`init` crea solo la configurazione. Per nuovi servizi, copia uno dei quattro profili starter MIT curati (`http-json@1`, `cli-command@1`, `event-worker@1`, `library-api@1`) nella tua area con `--from` (rieseguire il comando non sovrascrive mai un profilo esistente), poi aggiungi eventuali predicati `then` specifici del dominio (ad esempio `name = { type = "string" }` sotto):

```bash
drift new .drift/profiles/http-json@1.toml --from http-json@1
drift new .drift/profiles/orders-api@1.toml --from http-json@1
```

Per l'esempio guidato `item-get` qui sotto (che verifica `then.name`), salva questo profilo personalizzato minimo in `.drift/profiles/http-json@1.toml` (oppure aggiungi `name = { type = "string" }` a `[schema.then]` del profilo starter copiato) prima dello scaffold:

```toml
drift = "0.3"
profile = "http-json@1"

[schema.when]
request = { type = "string" }

[schema.then]
status = { type = "int" }
name = { type = "string" }
error = { type = "string" }
```

Poi genera il contratto (eredita la versione dello schema dal profilo):

```bash
drift new .drift/contracts/item-get.toml --profile http-json@1 --intent "Restituisce un articolo per id."
```

Per costruzione, uno scaffold appena generato **non può essere approvato subito**:
`indirect = "unknown"`, i valori `todo` e le domande aperte `[open.<id>]`
bloccano l'approvazione (`DR-E602`) finché non vengono risolti.

### 3. Compila Scope, Casi e Decision Card

Sostituisci i segnaposto con il comportamento reale della slice:

```toml
drift = "0.3"
id = "item-get"
intent = "Restituisce un articolo per id."

[use]
profile = "http-json@1"

[scope]
surface = "GET /items/{id}"
writes = []
reads = ["items"]
indirect = "none"

[bind]
code = ["src/main/java/example/items/**"]

[cases.found]
at = ["http"]
when.request = "GET /items/1"
then.status = 200
then.name = "lamp"

[cases.missing]
at = ["http"]
when.request = "GET /items/99"
then.status = 404
then.error = "not_found"

[decisions.cache-lookup]
kind = "choice"
ask = "Leggere direttamente dallo store primario o introdurre una cache in memoria?"
pick = "primary-store"
cases = ["found", "missing"]
note = "La latenza su nodo singolo è <2ms; una cache aggiunge complessità di invalidazione."
evidence = "observed"
why = "La lettura diretta mantiene la consistenza immediata senza stato aggiuntivo."
options.primary-store = { does = "Interroga lo store primario a ogni GET.", complexity = "1/4", effort_h = 1, risk = "1/4", undo = "easy", leverage = "3/4" }
options.read-through-cache = { does = "Mantiene gli articoli in cache per id con TTL.", complexity = "3/4", effort_h = 4, risk = "2/4", undo = "easy", leverage = "2/4" }
```

> **Nota sui commenti TOML:** DRIFT rifiuta i commenti `#` nei file `.toml` (`DR-E004`) affinché nessuna motivazione resti nascosta fuori dai pacchetti di revisione o dal digest. Inserisci il testo descrittivo in `intent`, `ask`, `note`, `why` o `because`.

### 4. Formatta, Controlla, Revisiona e Approva

```bash
drift fmt .drift                                      # Layout TOML canonico
drift check .drift                                    # Tutte le regole statiche in un solo passaggio
drift review .drift/contracts/item-get.toml --brief   # Pacchetto di revisione per l'owner (exit 1 finché non approvato)
drift approve .drift/contracts/item-get.toml --by alice
```

Per un handoff vincolato alla versione, esegui `drift review <file|dir> --detail guided --as json` e conserva il JSON nella sessione dell'host. Approvalo con `drift approve --reviewed FILE --expect-review REF --by OWNER`, dove `REF` è esattamente il valore `review_snapshot.review_ref` mostrato nel JSON. Lo snapshot vincola area, selettori, target, policy e contesto decisionale; non è una firma e non prova chi ha acconsentito (per sigilli crittografici remoti, firma `drift.signature-payload/2` con `drift-signature@v2` e verifica contro `--trust-root`). Per adapter multicanale e code ad alto volume, `drift review <file|dir> --as packet [--tier 0|1|2]` emette l'IR compatto `drift.decision-packet/1` con classi calcolate `C0–C4`, mentre **Pro** `drift review <file|dir> --as digest [--max-items N] [--rho X]` aggrega il cluster con backpressure `drift.cluster-digest/1`. Il comando `approve` legacy resta disponibile per approvazioni esplicite senza protezione dello snapshot.

Sulle postazioni desktop, `drift-ask-ui <file|dir>` automatizza questo handoff tramite il surface contract `/2` (`drift.ui-surface/1`, `ui-request/2`, `ui-gesture/2`) senza alcun demone in background: apre la finestra nativa Atmospheric DRIFT Observatory su Windows 10/11 e WSL2 (o un Observatory Deck locale monouso su `127.0.0.1` su macOS e Linux Desktop) per confrontare le card decisionali ancorate al riferimento non dominato con marker di dominanza, ispezionare i flussi `WHEN → THEN` e sigillare lo snapshot `--reviewed`, passando automaticamente alla CLI in sessioni headless/SSH/CI (`drift-ask-ui --status|--off|--on`; `[ui].theme = "auto|dark|light"` in `~/.config/drift/ui.toml` o `%APPDATA%\drift\ui.toml`).

Se `drift check` segnala un errore, esegui `drift explain <codice>` (ad esempio `drift explain DR-E601`) per vedere causa e correzione. `drift doctor` riassume l'intera area in una sola esecuzione in sola lettura (edizione, approvazione della config, profili, contratti, eventi, merge driver) e `drift completion <bash|zsh|fish|pwsh>` stampa uno script di completamento per la shell.

- Un contratto o un profilo non richiede un percorso: `drift show item-get`, `drift check item-get` e `drift prove item-get --events ev` leggono `.drift/contracts/item-get.toml` dell'area più vicina, e `drift show http-json@1` legge `.drift/profiles/http-json@1.toml`; un percorso esistente vince sempre.
- `drift show item-get --as text` (oppure `--as md`) stampa in una tabella i casi effettivi (propri, ereditati, esentati, rinviati) e gli invarianti; `drift show item-get#found` limita la vista, e `drift gate item-get#found --events ev --explain` la spiegazione, a un solo caso.

### 5. Vincoli Relazionali `then` e `[invariants]`

Oltre ai valori scalari puntuali, i contratti schema `0.3` esprimono vincoli di dominio direttamente in `.toml` (aggiungendo `body`, `price`, `tax`, `total` e `currency` a `[schema.then]`):

```toml
drift = "0.3"
id = "item-get"
intent = "Restituisce un articolo per id con postcondizioni relazionali."

[use]
profile = "http-json@1"

[scope]
surface = "GET /items/{id}"
writes = []
reads = ["items"]
indirect = "none"

[bind]
code = ["src/main/java/example/items/**"]

[invariants]
status = { in = [200, 400, 404] }
body = { keys = { forbid = ["password_hash", "internal_token"] } }

[cases.found]
at = ["http"]
writes = []
when.request = "GET /items/1"
then.status = 200
then.name = { len = { min = 1 } }
then.body = { keys = { allow = ["id", "name", "price", "tax", "total"] } }
then.price = 10.0
then.tax = 2.0
then.total = { min = 0.0, max = 10000.0, peer = { sum = ["then.price", "then.tax"] } }
then.currency = { not_in = ["UNKNOWN"] }
```

- **Tabelle relazionali `then` (`0.3`):** intervalli numerici (`min`, `max`), tolleranze (`eq` con `tol.abs` / `tol.rel`), traiettorie (`series`), lunghezze (`len.min`, `len.max`), insiemi finiti (`in`, `not_in`), affissi stringa (`prefix`, `suffix`, `contains`), chiavi ricorsive del payload (`keys.allow`, `keys.forbid`), confronti tra campi (`peer.le`, `peer.ge`, `peer.eq`), somme affini (`peer.sum`) e bilanci a partita doppia (`peer.balance`). Le mappe letterali usano `eq = { ... }`.
- **`[invariants]`, `[assurance.guards]` e frame `writes`:** `[invariants]` vale su tutti i casi; `cases.<id>.writes` restringe quali risorse di `scope.writes` un caso può mutare; `[assurance.guards]` dichiara glob statici `target` e guardie dinamiche `forbid_touched` sotto il sigillo separato `dr2a:`.
- **Vuoi usare Shadow Mode su un repository esistente?** `--state-dir` opera in modalità fail-closed: prima esegui `drift init <owner> --state-dir <dir>` dalla radice del repository. Vedi **[docs/adopt/existing-repo.md](adopt/existing-repo.md)**.
- **Vuoi un audit senza scritture?** Anteponi `DRIFT_NO_OPS_LOG=1` ai comandi `pure_read`: `status` (Free), oppure `plan` e `sweep` senza `--apply` né altre opzioni di scrittura (Pro+). L'intero albero delle directory rimane identico byte per byte: non vengono scritti né il log delle operazioni né la cache locale. `DRIFT_NO_CACHE=1` esclude solo la cache, non disattiva il log delle operazioni.
- **Ti servono budget di performance, ricevute di sicurezza, prove formali, replay di simulazioni, sequenze UI o parità di cutover?** Vedi le guide verticali in **[docs/workflows/](workflows/formal-and-regulated.md)**.

---

## Livello 1: Collegare i Test e Superare il Gate

Prima di eseguire i test, ogni caso del contratto risulta `missing`:

```text
item-get dr2b:<12-hex>: not green (proof.not_green); 2 missing
```

`<12-hex>` indica il riferimento calcolato dal tuo contratto e profilo.

### Opzione A: Java, Scala 3 / MUnit, Maven e sbt (`drift-junit` + `drift-maven-plugin`)

Aggiungi la dipendenza di test e il plugin al `pom.xml`:

```xml
<dependencies>
  <dependency>
    <groupId>io.github.rad-ox</groupId>
    <artifactId>drift-junit</artifactId>
    <version>0.15.0</version>
    <scope>test</scope>
  </dependency>
</dependencies>

<build>
  <plugins>
    <plugin>
      <groupId>io.github.rad-ox</groupId>
      <artifactId>drift-maven-plugin</artifactId>
      <version>0.15.0</version>
      <executions>
        <execution>
          <goals>
            <goal>prepare</goal>
            <goal>gate</goal>
          </goals>
        </execution>
      </executions>
    </plugin>
  </plugins>
</build>
```

Annota i test JUnit 5 con `@DriftCase` e leggi i valori attesi tramite `Drift.expect`, poi esegui `mvn verify`:

```java
@Test
@DriftCase(contract = "item-get", cases = "found", level = "http")
void returnsAnExistingItem() throws Exception {
    Drift.Case c = Drift.expect("item-get", "found");
    HttpResponse<String> r = send(c.whenString("request"));
    assertEquals(c.thenInt("status"), r.statusCode());
    assertEquals(c.thenString("name"), parseName(r.body()));
}
```

In **Scala 3 / sbt** (ad esempio **MUnit** `FunSuite`), risolvi `drift-junit` (`0.15.0`) dal repository Maven locale e chiama `Drift.expect(contract, caseId, level)` + `c.verify(...)`:

```scala
import drift.Drift

class ItemSuite extends munit.FunSuite:
  test("returns existing item") {
    val c = Drift.expect("item-get", "found", "http")
    val res = send(c.whenString("request"))
    c.verify("status", res.status, "name", res.name)
  }
```

- **Directory degli eventi:** `--events` si può omettere; `status`, `prove`, `gate` e `select` risolvono `[area].events` in `.drift/config.toml` o il più vicino `.drift/events`.
- **`verified` vs `bound`:** leggere/verificare ogni chiave `then` porta il caso a **`verified`**; passare senza controllare tutte le chiavi `then` lo mantiene **`bound`**.

### Opzione B: JavaScript / TypeScript (`@rad-ox/drift-bridge` · `bridges/drift.mjs`)

Installa il pacchetto locale in `vendor/` (`mkdir -p vendor && cp ~/.local/share/drift/bridges/drift-bridge-0.15.0.tgz vendor/ && npm install -D ./vendor/drift-bridge-0.15.0.tgz`):

```js
import { test } from 'node:test';
import { runDriftCase } from '@rad-ox/drift-bridge';

test('returns existing item', async (t) => {
  await runDriftCase({ contract: 'item-get', t, cases: ['found'], level: 'http' }, async (d) => {
    const res = await send(d.when('found', 'request'));
    await d.check('found', {
      status: res.status,
      name:   res.body.name,
    });
  });
});
```

```bash
drift run --events .drift-work/events-first --gate -- node --test
# Su Windows per shim .cmd (npm, npx, mvn): drift run --events .drift-work/events-first --gate -- cmd /c npm test
```

### Opzione C: Python 3 (`bridges/drift.py`)

```python
import drift

def test_found():
    def verify(d):
        res = send(d.when("found", "request"))
        d.check("found", {"status": res.status, "name": res.name})

    drift.run_drift_case(
        contract="item-get",
        test="test_items.py#test_found",
        cases=["found"],
        level="http",
        fn=verify,
    )
```

```bash
PYTHONPATH="$HOME/.local/share/drift/bridges" DRIFT_STRICT_WHEN=1 drift run --events .drift-work/events-first --gate -- pytest
```

### Altri Runtime (Go, Rust, V, C++20, C#, Godot GDScript, PHP, JUnit 4, COBOL)

Per Rust (Free+), usa il bridge nativo `drift_rust`: `integrations/rust/` è il percorso nel checkout dei sorgenti, `bridges/rust/` quello nel kit installato. Offline, estrai l'archivio `.crate` di `drift_rust` e usa il crate estratto come dipendenza di sviluppo locale in Cargo. Collega i test con `run_drift_case` per far emettere a Cargo gli shard di prova tramite il bridge nativo, senza script Python ad hoc.

Tutti i 12 bridge senza dipendenze—più l'esecuzione zero-binary tramite `drift.bridge-plan/2` (`.plans/<id>.plan.json`), `drift eval` e la certificazione black-box degli adapter (`drift bridge certify`, Free)—sono raccolti in un unico documento: **[docs/bridges.md](bridges.md)**.

---

## Livello 2 e Livello 3: Scalare a Team, Wave e Alta Assurance

Quando i Livelli 0–1 sono verdi sulle prime slice, aggiungi solo i moduli di workflow che servono davvero:

- **CI incrementale e wave multi-agente (`Pro`):** esegui solo i test impattati (`drift select --plan/--cmd/--build-graph`), riusa le prove delle slice intatte (`gate --base HEAD`), orienta gli agenti con `@recall`, pianifica wave parallele (`drift plan --pack ready --active --compile-edges`), verifica i confini della slice prima della review (`drift plan --verify-slice`), emetti certificati `drift.certificate/1` verificabili (`--certificates`) e genera scaffold da OpenAPI/AsyncAPI → **[docs/workflows/incremental-and-waves.md](workflows/incremental-and-waves.md)**.
  - **Triage delle sovrapposizioni tra worker:** esegui `drift plan .drift/contracts --overlaps compact --json` per distinguere i conflitti di mutua esclusione `ww:` (scrittura/scrittura) dalle dipendenze ordinate `rw:` (lettura/scrittura).
- **Igiene dello sweep (`Pro` e superiori; `--flow` richiede Enterprise):** con `[policy]` `pack = "core@1"`, usa `[policy].ignore` per fixture, valutazioni e spike e sopprimi così i rilievi `code.unowned_import` (e il rumore di dead-glob/simboli duplicati sui file ignorati). Gli elenchi grezzi `unowned` e `suggested_ignores` continuano a censire i file non associati a contratti. Usa invece `[policy].uncovered` per i moduli effettivi non ancora coperti da contratti.
- **Policy ad alta assurance e mutation proof (`Enterprise`):** attiva `[policy]` `pack = "core@1"` con `approvers` e `proof = "killed"` (`drift mutants`), audit cross-contratto (`sweep --flow --simplify`), spiegazioni di conflitto e relief witness (`review --base --explain-conflicts`) e attestazioni di rilascio firmate OpenSSH (`gate --attest --ssh-sign --trust-root --as junit`) → **[docs/workflows/incremental-and-waves.md](workflows/incremental-and-waves.md)** e **[docs/workflows/formal-and-regulated.md](workflows/formal-and-regulated.md)**.
  - **Cosa prova `killed`:** i test collegati rilevano mutazioni sintetiche delle asserzioni del contratto. Usa `drift mutants` con `--cases <id>` per concentrarti su un caso. Non è mutation testing del codice applicativo né una revisione avversariale del codice.
- **Workflow specialistici:**
  - **[Shadow Mode e Adozione Brownfield](adopt/existing-repo.md)** (`Free` / `Pro`)
  - **[Agenti AI, Hook e `drift-ask-ui`](adopt/ai-agents.md)** (`Free` / `Pro` / `Enterprise`)
  - **[Carve-Out Legacy e Cutover](workflows/legacy-cutover.md)** (JUnit 4, PHP, COBOL, WSDL, `[assurance.cutover]`)
  - **[Real-Time e Simulazione](workflows/realtime-and-simulation.md)** (`series`, `tol`, `peer.balance`, `sim-receipt/1`, budget zero-alloc)
  - **[Sequenze UI](workflows/ui-sequences.md)** (`drift.ui-observation/1`)
  - **[Grant, Patti Bilaterali e Federazione Multi-Repo](workflows/multi-repo-governance.md)** (`export grant`, `drift pact`, `export boundary`)

---

## Autocompletamento nell'Editor e LSP (VS Code, Neovim, Helix e JetBrains)

DRIFT include sia un server **LSP 3.17 Free in sola lettura (`drift lsp`)** con estensione VS Code a zero dipendenze (diagnostiche push/pull allineate a `drift check`, outline del contratto, hover compatto, go-to-definition confinato, `workspace/symbol` e formattazione opt-in—vedi **[docs/editors.md](editors.md)**) sia gli JSON Schema con descrizioni inline dei campi per contratti, profili, eventi di prova e `.drift/config.toml` (installati in `~/.local/share/drift/schemas/` su Linux/macOS e `%LOCALAPPDATA%\Programs\drift\schemas\` su Windows, oppure in `schemas/` nel repository).

Esegui `drift init <owner> . --taplo` per generare automaticamente `.taplo.toml` collegato a tutti i file `.drift/**/*.toml`, oppure aggiungi a `.vscode/settings.json` (con l'estensione **Even Better TOML** / Taplo):

```json
{
  "evenBetterToml.schema.associations": {
    ".*\\.drift/contracts/.*\\.toml$": "./schemas/drift-contract-0.3.schema.json",
    ".*\\.drift/profiles/.*\\.toml$": "./schemas/drift-profile-0.3.schema.json",
    ".*\\.drift/config\\.toml$": "./schemas/drift-config-0.3.schema.json"
  }
}
```

---

## Codici Diagnostici più Comuni (`DR-E*`)

Esegui `drift explain <CODICE>` per ottenere la spiegazione completa e la correzione suggerita.

| Codice | Nome | Significato e Correzione |
|---|---|---|
| `DR-E004` | `COMMENT_UNSUPPORTED` | I commenti `#` non sono ammessi nei file TOML di DRIFT. Sposta il testo in `intent`, `ask`, `note`, `why` o `because`. |
| `DR-E103` | `ID_MISMATCH` | Il campo `id = "..."` deve coincidere con il nome del file (`<id>.toml`). |
| `DR-E401` | `PROFILE_NOT_FOUND` | Il profilo indicato in `[use].profile` non è presente in `.drift/profiles/`. |
| `DR-E101` | `UNKNOWN_PREDICATE` | Un caso usa un predicato non dichiarato nel `[schema.when]` / `[schema.then]` del profilo. |
| `DR-E601` | `APPROVAL_STALE` | Il contratto o la configurazione sono stati modificati dopo l'approvazione. Revisiona con `drift review --brief` e riesegui `drift approve --by <owner>`. |
| `DR-E602` | `APPROVAL_BLOCKED` | Il contratto contiene ancora `indirect = "unknown"`, un valore `"todo"` o una domanda aperta `[open.<id>]` che blocca l'approvazione. |
| `DR-E603` | `APPROVER_UNKNOWN` | L'approvatore indicato in `[approval].by` non compare in `.drift/config.toml` `[policy].approvers`. |
