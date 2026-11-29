import { useId, useRef, useState } from "react";
import { useCommitComparison } from "../../hooks/useCommitComparison.js";
import styles from "./Toolbox.module.css";

//Disables the compare functionality and gives a good reason back
function disabledReason(mode, pair) {
  if (mode !== "compare") return "Switch to Compare mode to use this tool.";

  if (pair.length !== 2 || pair[0].position === pair[1].position) {
    return "Select two different commits on the timeline.";
  }

  if (pair.some((commit) => commit.status === "failed")) {
    return "Choose two commits with successful captures.";
  }

  if (pair.some((commit) => commit.status !== "complete" || !commit.image)) {
    return "Both screenshots must finish capturing first.";
  }

  return "";
}
// Really simple way to display the findings... We will need to discuss how we are actually
// going to display these, but for now this works
function Findings({ result }) {
  return (
    <>
      {result.changes.length > 0 ? (
        <ul className={styles.changes}>
          {result.changes.map(({ element, location, description, file_path }, i) => (
            <li key={i}>
              {(element || location) && (
                <strong>{[element, location].filter(Boolean).join(" · ")}</strong>
              )}
              <p>{description}</p>
              {file_path && <code>{file_path}</code>}
            </li>
          ))}
        </ul>
      ) : <p>No visible changes were reported.</p>}

      {result.limitations.length > 0 && (
        <>
          <h3>Limitations</h3>
          <ul>
            {result.limitations.map((text, i) => <li key={i}>{text}</li>)}
          </ul>
        </>
      )}
    </>
  );
}

function GroupingResults({ groups, onSelectCommit }) {
  return (
    <section className={styles.groupingResults} aria-label="AI commit groups" aria-live="polite">
      <h2>AI commit groups</h2>
      <div className={styles.groupingList}>
        {groups.map((group) => {
          const messages = [...new Set(
            group.members.map((member) => member.message).filter(Boolean),
          )];
          const websiteFiles = [...new Set(
            group.members.flatMap((member) => member.website_files),
          )];

          return (
            <article className={styles.groupCard} key={group.members[0].sha}>
              <h3>{group.title}</h3>
              <p>{group.explanation}</p>
              {group.likely_ui_milestone && (
                <p className={styles.milestone}>
                  Likely UI milestone — screenshot verification recommended
                </p>
              )}
              {messages.length > 0 && (
                <div>
                  <h4>Supporting commit messages</h4>
                  <ul>
                    {messages.map((message) => <li key={message}>{message}</li>)}
                  </ul>
                </div>
              )}
              {websiteFiles.length > 0 && (
                <div>
                  <h4>Changed website files</h4>
                  <ul>
                    {websiteFiles.map((path) => <li key={path}><code>{path}</code></li>)}
                  </ul>
                </div>
              )}
              {group.likely_ui_milestone && (
                <p>
                  <strong>Visual significance to verify with screenshots:</strong>{" "}
                  {group.visual_significance}
                </p>
              )}
              <h4>Member commits</h4>
              <ol>
                {group.members.map((member) => (
                  <li key={member.sha}>
                    <button
                      type="button"
                      className={styles.groupMember}
                      onClick={() => onSelectCommit(member.sha)}
                      aria-label={`Select commit ${member.sha.slice(0, 7)}: ${member.message}`}
                    >
                      <code>{member.sha.slice(0, 7)}</code>
                      <span>{member.message || "No commit message"}</span>
                    </button>
                  </li>
                ))}
              </ol>
            </article>
          );
        })}
      </div>
    </section>
  );
}

function PairTools({
  jobId,
  pagePath,
  pair,
  reason,
  open,
  setOpen,
  mode,
  grouping,
  onGroupCommits,
  onSelectCommit,
  canGroupCommits,
}) {
  const { record, busy, compare } = useCommitComparison();
  const panelId = useId();
  const heading = useRef(null);
  const hint = reason || (busy ? "A comparison is in progress." : "");

  function run() {
    if (hint) return;

    compare(jobId, pair[0].position, pair[1].position);
    setOpen(false);
    requestAnimationFrame(() => heading.current?.focus());
  }

  return (
    <>
      <aside className={styles.dock} aria-label="Project tools" data-html2canvas-ignore="true">
        <button
          type="button"
          className={styles.header}
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setOpen(!open)}
        >
          <span className={styles.dot} aria-hidden="true" /> Toolbox
        </button>

        <div id={panelId} className={styles.body} hidden={!open}>
          <button
            type="button"
            className={styles.tool}
            disabled={Boolean(hint)}
            aria-describedby={hint ? `${panelId}-hint` : undefined}
            onClick={run}
          >
            <span aria-hidden="true">✨</span> Compare these two commits
          </button>
          {hint && <p id={`${panelId}-hint`} className={styles.hint}>{hint}</p>}
          {mode === "standard" && (
            <>
              <button
                type="button"
                className={styles.tool}
                disabled={!canGroupCommits || grouping?.status === "loading"}
                onClick={onGroupCommits}
              >
                <span aria-hidden="true">✨</span>
                {grouping?.status === "loading" ? "Grouping commits…" : "Group commits with AI"}
              </button>
              {grouping?.status === "error" && (
                <p className={styles.hint} role="alert">{grouping.message}</p>
              )}
            </>
          )}
        </div>
      </aside>

      {mode === "standard" && grouping?.status === "complete" && (
        <GroupingResults
          groups={grouping.groups}
          onSelectCommit={onSelectCommit}
        />
      )}

      {record && (
        <section
          className={styles.observations}
          aria-labelledby={`${panelId}-title`}
          data-html2canvas-ignore="true"
        >
          <h2 id={`${panelId}-title`} ref={heading} tabIndex={-1}>
            Observations from compare
          </h2>
          <p className={styles.meta}>
            <code>{pair[0].sha.slice(0, 7)} → {pair[1].sha.slice(0, 7)}</code>
            {pagePath && <> · <code>{pagePath}</code></>}
          </p>

          <div aria-live="polite">
            {busy && (
              <p>{record.status === "queued" ? "Comparison queued…" : "Comparing screenshots…"}</p>
            )}
            {record.status === "complete" && <Findings result={record.result} />}
            {(record.status === "failed" || record.status === "error") && (
              <>
                <p>{record.error_message || "The comparison could not be completed."}</p>
                <button type="button" className={styles.tool} onClick={run}>
                  Retry comparison
                </button>
              </>
            )}
          </div>
        </section>
      )}
    </>
  );
}

export default function Toolbox({
  jobId,
  pagePath,
  mode,
  commits,
  grouping,
  onGroupCommits,
  onSelectCommit,
}) {
  const [open, setOpen] = useState(false);

  // The backend uses the lower capture position as "before", even if picked second.
  const pair = commits.filter(Boolean).sort((a, b) => a.position - b.position);
  const reason = disabledReason(mode, pair);
  const key = [jobId, mode, ...pair.map((commit) => commit.position), Boolean(reason)].join("/");

  return (
    <PairTools
      key={key}
      jobId={jobId}
      pagePath={pagePath}
      pair={pair}
      reason={reason}
      open={open}
      setOpen={setOpen}
      mode={mode}
      grouping={grouping}
      onGroupCommits={onGroupCommits}
      onSelectCommit={onSelectCommit}
      canGroupCommits={commits.some(Boolean)}
    />
  );
}