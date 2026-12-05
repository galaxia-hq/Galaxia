<div align="center">

<img src="assets/hero.svg" alt="Galaxia" width="560">

# Galaxia: A Platform for Omniscient Agents

[![Blog](https://img.shields.io/badge/Blog-read%20more-purple)](https://galaxia-hq.github.io/)
[![Docs](https://img.shields.io/badge/Docs-galaxia--hq.github.io%2Fdocs-green)](https://galaxia-hq.github.io/docs/)
[![Works with Claude Code, Codex, Antigravity, OpenCode and Pi](assets/works-with.svg)](#quickstart)

[What is Galaxia](#what-is-galaxia) · [Install](#install) · [Quickstart](#quickstart) · [Apps](#apps) · [Agents working together](#agents-working-together) · [How it works](#how-it-works) · [Extending Galaxia](#extending-galaxia) · [Developing Galaxia](#developing-galaxia)

</div>

---

## What is Galaxia

Galaxia is a platform where AI agents work with you across different apps (notes, a browser, Slack, a LaTeX
editor, or an app you build yourself), and know what you and your other agents have done in each of them. Galaxia
separates **apps** from **agents**: agents are persistent users of the apps, like you, and every agent and app
shares one context, managed by the [Actor-Gatherer framework](https://galaxia-hq.github.io/posts/actor-gatherer/).
Galaxia:

- **Gives agents the overall context:** what you asked other agents, what they did, and what you did yourself in
  any app, so a requirement you stated once doesn't need repeating in the next task or the next app,
- **Provides agents as a service for apps:** an app can use persistent agents that already know your context,
  without running agents or managing context itself, and
- **Runs on existing harnesses:** Claude Code, Codex, Antigravity, OpenCode and Pi.

Without Galaxia, each app has its own agent with its own context, and none of them sees what you did elsewhere: an
agent helping you write a blog post doesn't know about the code you just changed with another agent.

<p align="center">
  <img src="assets/overview.png" alt="Left: Slack, Chat and Browser each run their own agent with its own context, and the user uses each one separately. Right: in Galaxia, the user uses all applications (Chat, Notes, Browser, Slack), which connect to an agent layer of persistent agents sharing one context." width="900">
</p>
<p align="center"><em>Left: each app has its own agent and context. Right: in Galaxia, persistent agents share one
context and can use every app through one interface.</em></p>

---

## Install

You need macOS or Linux, Python 3.11+, [Node.js](https://nodejs.org) 22.13+ and git, and at least one coding agent
installed and signed in: Claude Code, Codex, Antigravity, OpenCode or Pi. Galaxia runs the ones it finds on your
machine. Antigravity also needs `GEMINI_API_KEY` set.

```bash
git clone https://github.com/galaxia-hq/Galaxia && cd Galaxia
python3 -m venv .venv && .venv/bin/pip install -e .      # Galaxia, with ag and its support for each coding agent
node build.mjs                                           # builds the page (else the first start does)
source .venv/bin/activate                                # puts `galaxia` on your PATH
```

### Set the Gatherer's model

The Gatherer uses an LLM to decide what context each agent gets, so you must set the model it uses. It can be a
coding agent, running on your own Claude or ChatGPT login:

```bash
galaxia config model claude-code/sonnet                  # runs Claude Code for the Gatherer
galaxia config model codex/gpt-6-sol                     # runs Codex; needs pip install -e ".[codex]"
```

Or an API-based model, called through [LiteLLM](https://docs.litellm.ai/docs/providers), named as
`provider/model`, with that provider's API key set:

```bash
galaxia config model openai/gpt-6-sol                    # the key from OPENAI_API_KEY
export OPENAI_API_KEY=...
```

`galaxia config model` alone shows the model that is set. You can also set it in Galaxia's Settings, under
**Gatherer model**.

## Quickstart

Start Galaxia:

```bash
galaxia start                                            # http://127.0.0.1:4200, opened in your browser
```

The first start also installs Galaxia's [apps](#apps) in the background. Then start an agent: a new tab shows a box
that says **Message a new actor**. Type what you want done and press Enter. Each agent Galaxia runs is called an
*actor*, and under the box you choose:

- **In:** the group the actor joins. Actors in the same group share context, so each one knows what the others
  have done, whichever coding agent runs them. Actors in different groups don't share context.
- **Directory:** the folder the actor works in.
- **On:** the coding agent that runs it, such as Claude Code or Codex.

The actor appears in the list on the left, where you can follow it and keep talking to it.

You can also start an actor from a terminal. It works in the folder you run the command in, and your terminal is
attached to it:

```bash
galaxia claude "Add a README to this project"            # Claude Code
galaxia codex --group backend "Fix the failing tests"    # Codex, in the group backend
```

`galaxia antigravity`, `galaxia opencode` and `galaxia pi` start the other coding agents. What you type goes to the
actor, and what it prints shows in your terminal. Closing the terminal only detaches it: the actor keeps working,
and it's in the list like any other.

To stop or update Galaxia:

```bash
galaxia status                                           # what is running
galaxia stop                                             # stops the page's server; your actors keep running
galaxia stop --all                                       # stops everything, actors included
galaxia update                                           # updates Galaxia to its repository's newer commits
```

`galaxia update` first says what will change and what restarting will close, then runs the tests the change can
affect, then updates. Run `galaxia --help` for every command, or see
[The `galaxia` command](https://galaxia-hq.github.io/docs/cli/) in the docs, which also covers the settings file.

## Apps

Galaxia's apps open beside your actors, and your actors can use them too. Each one is a repository of its own,
installed by Galaxia's first start:

| App | What it does |
|---|---|
| [Files](https://github.com/galaxia-hq/galaxia-files) | Open a folder's files, see what your actors changed, and edit them. |
| [Notes](https://github.com/galaxia-hq/galaxia-notes) | Pages of to-dos, lists and notes, that you can send to actors line by line. |
| [Browser](https://github.com/galaxia-hq/galaxia-browser) | A browser you and an agent use together. |
| [LaTeX Editor](https://github.com/galaxia-hq/galaxia-latex) | Edit a paper's LaTeX live with your actors, build it and see the PDF. |
| [DocWriter](https://github.com/galaxia-hq/galaxia-docwriter) | Write with an agent that proposes its edits beside your text. |
| [Paper news](https://github.com/galaxia-hq/galaxia-paper-news) | New arXiv papers each weekday, with picks for your research. |
| [Slack](https://github.com/galaxia-hq/galaxia-slack) | Your Slack messages as they arrive, and replies agents draft for you to send. |
| [Terminal](https://github.com/galaxia-hq/galaxia-terminal) | Your own shell in a folder, beside your actors. |

Install, update or remove apps from Settings, under **Apps**, or with `galaxia apps`. Chat, the list of actors, the
new tab's page and Settings are Galaxia's own apps, in [`apps/`](apps/).

## Agents working together

Every actor is told about the others in its group, and about `galaxia actors`, a command it runs in its shell:

```bash
galaxia actors                                           # the other actors of this group, and what each is doing
galaxia actors who src/app.py                            # which actors changed a file
galaxia actors send 1a2b3c4d "I'm editing app.py"        # a message to one, typed into its conversation
galaxia actors new --subagent "Check the tests"          # a new actor, for a part of its task
galaxia actors send coordinator "..."                    # a message to the coordinator agent over it
```

A **coordinator agent** coordinates the actors of a folder of the list. Start one from a group's or a folder's
**+** menu, and talk to it like any actor: "after actor A is done, tell actor B to do X", or "when A is done, start
another actor on what it left". When an actor finds another one working on its files or on the same task, it stops
and tells the coordinator agent, which decides who does what and tells each actor.

## How it works

<p align="center">
  <img src="assets/architecture.png" alt="Galaxia's architecture. The user reaches the application layer's user interface (Chat, Galaxia manager, Notes, Browser, Slack), which talks to the platform server, which talks to the app backends. Below, the agent layer has AgentAPI on top, then execution and coordination (Claude Code, Codex and Gemini agents), then context management and storage (Actor-Gatherer)." width="420">
</p>

Galaxia has two layers:

- **The application layer** runs the apps that you and your agents share. Each app has a user interface, which
  Galaxia shows beside the others, and an agent interface, the tools agents use. The **platform server** handles
  every call between the user interface, the apps and the agents: it routes them, checks access (which agents may
  use which apps), and controls concurrency (keeping an agent from editing a file you are editing). It also runs
  each app's backend.
- **The agent layer** runs the agents. Every call between the two layers goes through **AgentAPI**. **Execution and
  coordination** runs agents on existing harnesses, such as Claude Code and Codex, and passes messages between
  them. **Context management and storage** records events from every app in a shared data layer, and uses
  [Actor-Gatherer](https://galaxia-hq.github.io/posts/actor-gatherer/) to decide what goes into each model call.

Because agents persist across apps, several apps can work with the same agent. The
[blog post](https://galaxia-hq.github.io/posts/galaxia/) describes the design in more detail.

## Extending Galaxia

Galaxia is extensible. You can:

- [write an app](https://galaxia-hq.github.io/docs/developers/writing-an-app/), in Python or
  [TypeScript](https://galaxia-hq.github.io/docs/developers/typescript-backends/), with a panel built on the
  [panel kit](https://galaxia-hq.github.io/docs/developers/panel-kit/), so you and your agents can work in it,
- [add a harness](https://galaxia-hq.github.io/docs/developers/harnesses/), so Galaxia can run another coding agent,
  or
- write your own context policy, which decides what each agent's context holds (the built-in one is
  [`proactive_context_manager`](galaxia/agents/context/policies/proactive_context_manager/), and the interface a
  policy implements is in [`galaxia/agents/context/interface/`](galaxia/agents/context/interface/)).

See [For developers](https://galaxia-hq.github.io/docs/#for-developers) in the docs.

## Developing Galaxia

[DEVELOPING.md](DEVELOPING.md) covers working on Galaxia itself: the repository's layout, building from source,
running the tests, and CI. [DESIGN.md](DESIGN.md) is the design, and the log of how it was built.
