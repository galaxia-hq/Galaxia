"""FORWARDER, for one release (step 22.2): the context server of before step 22.2 started a worker per group by this
package's path (`python -P -m galaxia.agents.context.worker`, over stdio), and a router still running from before an
update starts its workers again by it. Run so, it answers the JSON lines of before on stdin and stdout with the context
service's ops in their lanes (legacy.py's `serve_stdio`); and its workers start their policies' jobs by
`galaxia.agents.context.worker.jobs` (jobs.py here: galaxia/agents/context/jobs.py's). The protocol is
galaxia/agents/protocols/context.json's; the ops are galaxia/agents/context/ops.py's. Nothing imports it; deleted once
no router of before runs."""
