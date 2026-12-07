<div align="center">

<img src="assets/hero.svg" alt="Galaxia" width="560">

# Galaxia: A Platform for Omniscient Agents

[![Blog](https://img.shields.io/badge/Blog-read%20more-purple)](https://galaxia-hq.github.io/)
[![Docs](https://img.shields.io/badge/Docs-galaxia--hq.github.io%2Fdocs-green)](https://galaxia-hq.github.io/docs/)
[![Works with Claude Code, Codex, Antigravity, OpenCode and Pi](assets/works-with.svg)](#quickstart)

[What is Galaxia](#what-is-galaxia) · [Install](#install) · [Quickstart](#quickstart) · [Apps](#apps) · [Desktop app](#desktop-app) · [Agents working together](#agents-working-together) · [How it works](#how-it-works) · [Extending Galaxia](#extending-galaxia) · [Developing Galaxia](#developing-galaxia)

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

<sub>Requires macOS or Linux, Python 3.11+, [Node.js](https://nodejs.org) 22.13+ (the platform runs on it), git, and a
coding agent you are signed in to: Claude Code, Codex, Antigravity (with `GEMINI_API_KEY` set), OpenCode or Pi.</sub>

```bash
git clone https://github.com/galaxia-hq/Galaxia && cd Galaxia
python3 -m venv .venv && .venv/bin/pip install -e .      # Galaxia, with ag and its support for each coding agent
node build.mjs                                           # builds the page (else the first start does)
source .venv/bin/activate                                # puts `galaxia` on your PATH
```

### Set the Gatherer's model

Galaxia manages context with [Actor-Gatherer](https://galaxia-hq.github.io/posts/actor-gatherer/), whose Gatherer needs a model. Set it to a coding
agent, running on your own Claude or ChatGPT login:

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
galaxia start desktop                                    # or in the desktop app
```

The first start also installs Galaxia's [apps](#apps) in the background. Then start an agent: a new tab shows a box
that says **Message a new actor**. Type what you want done and press Enter. Each agent Galaxia runs is called an
*actor*, and under the box you choose:

- **In:** the group the actor joins. Actors in the same group share context, so each one knows what the others
  have done, whichever coding agent runs them. Actors in different groups don't share context.
- **Directory:** the folder the actor works in.
- **On:** the coding agent that runs it, such as Claude Code or Codex.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="assets/new-actor-dark.png"><img src="assets/new-actor.png" alt="A new tab: the box Message a new actor, holding a request to plan a release on a Notes page and do its first to-do, with In catalogue, Directory /tmp/catalogue and On Claude Code under it; below, buttons to open Browser, DocWriter, Files, LaTeX Editor, Notes, Paper news, Slack and Terminal." width="600"></picture>
</p>

The actor appears in the list on the left, where you can follow it and keep talking to it in its Chat.

### Working across apps

Apps open beside an actor's Chat, in the same tab: ⌘-click an app in the list, or click a link the actor gives you.
Actors use the same apps you do. Below, the actor was asked to plan a release in Notes, make the first change, and
show it in Files. It made the Notes page and ticked the to-do it did. Once Files was open, it opened `catalogue.py`
there at line 33, where its new function starts, and Files marks the lines it changed with its avatar. Its replies
link to the page and the file, and each link opens the app at what it names.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="assets/work-across-apps-dark.png"><img src="assets/work-across-apps.png" alt="Galaxia with one task open: on the left, the list with the group catalogue, its actor and the apps Notes and Files; top middle, Notes showing the page Release 0.2 with three to-dos, the first ticked; top right, Files showing catalogue.py at line 33, where the actor's new function by_author starts, its changes marked with its avatar; below, the actor's Chat: the request and its reply linking to the Notes page and catalogue.py, then a request to show by_author in Files and its answer." width="900"></picture>
</p>

It works the other way too: you can point an actor at something in an app without copying it into a message, such
as a line of Notes, text selected in Files, or an element of a page in the Browser. And actors in the same group
share context, so another actor asked to "do the next to-do" knows about the page and what the first one changed.

You can also start an actor from a terminal. It works in the folder you run the command in, and your terminal is
attached to it:

```bash
galaxia claude "Add a README to this project"            # Claude Code
galaxia --group backend codex "Fix the failing tests"    # Codex, in the group backend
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

Galaxia's apps are familiar ones (a notebook, a file editor, a browser, Slack), made to work with agents. What
sets them apart from their usual versions is how you and your agents refer to what is in them. An agent can point you
at something in an app, such as a Notes page, a line of a file, or an element of a page, with a link that opens it
there, and the app shows what each agent did in it. And you can point an agent at something in an app, such as a line,
a selection, or a part of a page, without copying it into a message.

Each app is a repository of its own, with a README on what it does, installed by Galaxia's first start the same way
any third-party app is installed:

| App | What it is | With agents |
|---|---|---|
| [Files](https://github.com/galaxia-hq/galaxia-files#readme) | A folder's files, to read and edit: text, images, PDFs, sound and video. | Marks which actor changed which files and lines, with its avatar. Select text and **Send to an actor**; an actor opens a file at a line for you. |
| [Notes](https://github.com/galaxia-hq/galaxia-notes#readme) | Pages of to-dos, lists, tables and pictures: a notebook for each group. | Send a line, or several, to an actor (or type @), and follow it on the Work page. Actors read and change pages, and link to them in their replies. |
| [Browser](https://github.com/galaxia-hq/galaxia-browser#readme) | A Chrome tab you and an agent share. | You see each of the agent's actions on the page as it makes it, and it's told what you do there. **Pick** an element or an area of the page to show it to the agent. |
| [LaTeX Editor](https://github.com/galaxia-hq/galaxia-latex#readme) | A paper's LaTeX, built as you edit, with its PDF beside it and SyncTeX between them. | It has an agent of its own, and your actors can edit the same files with you at once. Select text and send it to an actor. |
| [DocWriter](https://github.com/galaxia-hq/galaxia-docwriter#readme) | A draft you write with an agent. Built on [DocWriter](https://github.com/docwriter-org/docwriter) (MIT). | The agent's edits are proposed beside your text until you accept them, and you discuss them with it in comment threads. |
| [Paper news](https://github.com/galaxia-hq/galaxia-paper-news#readme) | Each weekday's new arXiv papers in your categories. | Its agent picks the papers related to your research and tells you about them. |
| [Slack](https://github.com/galaxia-hq/galaxia-slack#readme) | Your Slack conversations, as messages arrive. | **Reply with agent** or **Draft with agent** on a message. Agents are told of new messages while they work with it, and only you send what they draft. |
| [Terminal](https://github.com/galaxia-hq/galaxia-terminal#readme) | Your own shell in a folder, beside your actors. | None: it's yours alone, and gives agents no tools. |

Install, update or remove apps from Settings, under **Apps**, or with `galaxia apps`. Chat, the list of actors, the
new tab's page and Settings are Galaxia's own apps, in [`apps/`](apps/).

### Your own apps

You can build apps of your own, in two ways:

- **Install them in Galaxia.** Write an app (its manifest, a backend in Python or TypeScript, and a panel), and
  install it from its folder or its git repository, as Galaxia's own apps are:

  ```bash
  galaxia apps install ./my-app                          # or a git URL
  ```

  Galaxia shows what the app may do and asks before it installs it. Then its panel opens beside your actors, and
  your actors can use its tools.
- **Use Galaxia's agents from an app you build outside Galaxia.** A program, a script or a desktop app of your own,
  run by you, can connect to a running Galaxia. Agents then get its tools and can message it, and it can message
  them, with the context of everything else you do in Galaxia. It doesn't need to run agents or manage their
  context itself:

  ```python
  from galaxia_app import connect
  galaxia = connect(group="research")                    # its app.toml from the folder it runs in
  ```

  For a whole example, see [Messenger](examples/messenger/): a messaging app with its own page, where you write to
  your agents and they answer.

See [Writing an app](https://galaxia-hq.github.io/docs/developers/writing-an-app/) in the docs for both.

## Desktop app

Galaxia also runs as a desktop app: the same page in a window of its own, where the Browser app's pages are real
Chromium pages rather than a picture of a hidden Chrome tab, and a tab can be dragged out into a window of its own.
Start it with:

```bash
galaxia start desktop
```

The first time, this downloads Electron (about 120 MB) and builds the app. After that it opens in a few seconds, and
it's rebuilt each time, so it stays current after a `git pull`. If it's already open, its window comes to the front.
On a Mac it runs as **Galaxia**, with its own name and icon in the Dock, and you can open it from there too. Opened
that way while Galaxia isn't running, it starts Galaxia itself, which needs `galaxia` on your login shell's PATH.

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
  them. **Context management and storage** records events from every app in a shared data layer, and manages
  context with [Actor-Gatherer](https://galaxia-hq.github.io/posts/actor-gatherer/).

Because agents persist across apps, several apps can work with the same agent. The
[blog post](https://galaxia-hq.github.io/posts/galaxia/) describes the design in more detail.

## Extending Galaxia

Galaxia is extensible. You can:

- [write an app](https://galaxia-hq.github.io/docs/developers/writing-an-app/), with its backend in Python or
  TypeScript and a panel built on Galaxia's panel kit, so you and your agents can work in it,
- [add a harness](https://galaxia-hq.github.io/docs/developers/harnesses/), so Galaxia can run another coding agent,
  or
- write your own context policy, which decides what each agent's context holds (the built-in one is
  [`proactive_context_manager`](galaxia/agents/context/policies/proactive_context_manager/), and the interface a
  policy implements is in [`galaxia/agents/context/interface/`](galaxia/agents/context/interface/)).

See [For developers](https://galaxia-hq.github.io/docs/#for-developers) in the docs.

## Developing Galaxia

[DEVELOPING.md](DEVELOPING.md) covers working on Galaxia itself: the repository's layout, building from source,
running the tests, and CI. [DESIGN.md](DESIGN.md) is the design, and the log of how it was built.
