// WHAT THE BACKEND IS DOING, in Sandboxes' panel: its jobs, each a title and its steps as they go -- and what a job asks,
// answered here: a folder there already where a folder of this Mac is to be copied (into it, another folder, or no
// copy; the backend's `answer`).
import { useState } from "react";
import { answerBody, type Asking, type Job } from "./model";

export function Jobs({ jobs, answer }: { jobs: Job[]; answer(body: Record<string, string>): void }) {
  if (!jobs.length) return null;
  return (
    <section className="sbx-jobs" aria-label="Progress">
      <h2>Progress</h2>
      <ul>
        {[...jobs].reverse().map((j) => (
          <li key={j.id} className={`sbx-job ${j.state}`} data-job={j.what}>
            <div className="sbx-line">
              <b>{j.title}</b>
              <span className="sbx-state">
                {j.state === "running" ? "working…" : j.state === "done" ? "done" : "failed"}
              </span>
            </div>
            <ol>
              {j.steps.map((s, i) => (
                <li key={i} className={s.state}>
                  <span className="sbx-mark" aria-hidden="true">
                    {s.state === "done" ? "✓" : s.state === "failed" ? "✗" : "…"}
                  </span>
                  {s.text}
                  {s.said ? <span className="sbx-said"> · {s.said}</span> : null}
                </li>
              ))}
            </ol>
            {j.asking && j.state === "running" ? <Asked key={j.asking.id} job={j} answer={answer} /> : null}
            {j.error ? <p className="sbx-error">{j.error}</p> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** What a job asks, answered: a folder there already where a folder of this Mac is to be copied -- into it, another
 * folder there (its full path), or no copy. */
function Asked({ job, answer }: { job: Job; answer(body: Record<string, string>): void }) {
  const a = job.asking as Asking;
  const [other, setOther] = useState<string | null>(null);
  const body = other === null ? null : answerBody(job, "other", other);
  return (
    <div className="sbx-ask sbx-there" role="group" aria-label="Where to copy it">
      <span>
        <code>{a.folder}</code> is there already on {a.machine}. Copy <code>{a.from}</code> into it?
      </span>
      {other === null ? (
        <span className="sbx-acts">
          <button type="button" className="primary" onClick={() => answer({ job: job.id, choice: "into" })}>
            Copy into it
          </button>
          <button type="button" onClick={() => setOther("")}>
            Pick another folder
          </button>
          <button type="button" onClick={() => answer({ job: job.id, choice: "skip" })}>
            Don't copy
          </button>
        </span>
      ) : (
        <form
          className="sbx-acts"
          onSubmit={(e) => {
            e.preventDefault();
            if (body) answer(body);
          }}
        >
          <label>
            <span>Folder there</span>
            <input
              value={other}
              autoFocus
              placeholder={`${a.folder}-2`}
              onChange={(e) => setOther(e.currentTarget.value)}
            />
          </label>
          <button type="submit" className="primary" disabled={!body}>
            Copy there
          </button>
          <button type="button" onClick={() => setOther(null)}>
            Back
          </button>
        </form>
      )}
    </div>
  );
}
