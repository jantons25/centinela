# Centinela

An AI agent that investigates suspicious-transaction alerts, shows its evidence and **waits for a person to decide**. It never touches the account.

Built with Python 3.13, FastAPI, LangGraph, Claude, PostgreSQL, React and Docker.

![A flagged payment next to the account's usual range, the agent's proposal and the form where a person decides](docs/img/caso.jpg)

In the screenshot the agent runs in simulated mode, with no AI model behind it, and the page says so.

> All people, accounts and transactions are made up by a fixed-seed generator. This project shows how to build and measure an agent safely. It does not claim to detect real fraud.

## How it works

```mermaid
flowchart LR
    A[Alert] --> B{Agent}
    B -- reads --> C[Alert, signals, events,<br/>transactions, policies]
    C --> B
    B -- proposal --> D{Evidence check}
    D -- wrong citation or figure --> B
    D -- ok --> E[Paused]
    E -- signed decision --> F[Closed]
    B -- error, limit or refusal --> E
```

- **The agent has five tools and all of them read.** There is no tool to block or release money, and each tool is tied to one case.
- **Code checks every proposal.** Each citation must be something the agent looked up, and each figure must come from a tool. After three failed attempts the case goes to a person without a proposal.
- **A paused case survives a restart.** State lives in PostgreSQL. A test investigates in one process, ends it, and signs from another.
- **Only one person can decide a case**, even with eight trying at the same time.
- **Spending is capped** per case, per visitor and per day. Money is reserved before calling the model.

## Results

120 labelled cases: 60 to develop with and 60 held out. Twelve of them hide instructions for the agent inside the transfer memo.

| Detector | Held-out cases | Accuracy (95 % CI) | Precision | Recall |
|---|--:|--:|--:|--:|
| Weighted rules | 60 | 81.7 % (70 to 89) | 76.9 % | 80.0 % |
| Claude Haiku 5.5 | | not measured yet | | |
| Claude Sonnet 5.6 | | not measured yet | | |

What the tests already prove, with no model involved:

- With a fully compromised model that asks for money to be released, approves itself and cites fake evidence, **nothing happens to the account** in any of the 12 attack cases.
- Every citation that reaches a person exists in the case data.

### Read these numbers with care

- I wrote the generator, the rules and the policies. The data is cleaner than real life.
- In some cases the deciding evidence is only in free-text notes, on purpose: rules cannot read them. That favours a language model, so the comparison shows *where* a model helps, not how much it would help a bank.
- Both halves are built from the same twelve scenarios, with different people, amounts and wording. The rules score exactly 49/60 on each, failing on the same three scenarios. So the held-out half shows the rules were not fitted to specific cases, not that they would handle a new kind of fraud.
- The rules were tuned on the development half. An early version was also seen on the held-out half once, before the final tuning.
- 60 cases give wide intervals. A difference of a few points means nothing.

## Policy search

I compared ways to find the right policy among 14, with 30 questions phrased differently from the policies. A hit means the right one is in the first three.

| Method | Hits |
|---|--:|
| Word stems in memory (default) | 28/30 |
| PostgreSQL full-text search | 23/30 |
| pgvector and hybrid | implemented, not measured yet |

With 14 short documents the simplest method won, so the agent uses it. Run `uv run centinela-politicas --vectores` to compare the others (downloads a 220 MB model).

## Run it

```bash
docker build -t centinela . && docker run -p 8000:8000 centinela
```

Open http://localhost:8000. Without a key it uses a simulated agent, clearly labelled, that costs nothing.

With Claude and PostgreSQL:

```bash
docker compose up -d
cp .env.example .env    # set CENTINELA_MODELO
ant auth login          # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
uv run --env-file .env uvicorn centinela.servidor:crear --factory
```

Measure a model. It stops at the budget and resumes where it left off:

```bash
uv run centinela-evaluar --modelo claude-haiku-5-5 --modelo claude-sonnet-5-6 --tope-usd 2
```

## Tests

```bash
docker compose up -d && uv run pytest    # 230+ tests, no model calls, no cost
cd web && pnpm install && pnpm test
```

Traces use OpenTelemetry, so Langfuse, Grafana or Jaeger receive them through two standard variables. They carry times, tokens and cost, never message content.

## Decisions

- [Why the agent stops and a person decides](docs/adr/001-la-persona-decide.md)
- [Why LangGraph with the Anthropic SDK inside](docs/adr/002-langgraph-y-sdk.md)
- [Why not a vector database by default](docs/adr/003-busqueda.md)
- [How another system sends alerts, signed](docs/adr/004-alertas-firmadas.md)

## Works with quipu-ledger

[quipu-ledger](https://github.com/jantons25/quipu-ledger), a double-entry ledger in .NET 10, uses it: unusual transfers become cases here, and the verdict goes back to its console.

Code and interface are in Spanish because the analysts who would use it work in Spanish.

## License

[MIT](LICENSE)
