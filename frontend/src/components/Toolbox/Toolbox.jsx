import { useId, useRef, useState } from "react";
import { useCommitComparison } from "../../hooks/useCommitComparison.js";
import DownloadButton from "../DownloadButton/DownloadButton.jsx";
import styles from "./Toolbox.module.css";

function disabledReason(pair) {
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
function Findings({ result, format }) {
  return (
    <>
      {result.changes.length > 0 ? (
        format === "table" ? (
          <div className={styles.tableWrap}>
            <table className={styles.comparisonTable}>
              <thead>
                <tr>
                  <th scope="col">Element</th>
                  <th scope="col">Location</th>
                  <th scope="col">Description</th>
                  <th scope="col">File</th>
                </tr>
              </thead>
              <tbody>
                {result.changes.map(({ element, location, description, file_path }, i) => (
                  <tr key={i}>
                    <td>{element || "—"}</td>
                    <td>{location || "—"}</td>
                    <td>{description}</td>
                    <td>{file_path ? <code>{file_path}</code> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className={styles.paragraphs}>
            {result.changes.map(({ element, location, description, file_path }, i) => (
              <article key={i}>
                {(element || location) && (
                  <p><strong>{[element, location].filter(Boolean).join(" · ")}</strong></p>
                )}
                <p>{description}</p>
                {file_path && <p><code>{file_path}</code></p>}
              </article>
            ))}
          </div>
        )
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

function GroupingResults({ groups, onSelectCommit, canDownload, downloadHint, onDownload, downloadError }) {
  return (
    <section className={styles.groupingResults} aria-label="AI commit groups" aria-live="polite">
      <div className={styles.resultTitle}>
        <h2>AI commit groups</h2>
        <DownloadButton
          label={canDownload ? "Download both AI responses as a Word document" : downloadHint}
          onClick={onDownload}
          disabled={!canDownload}
          className={styles.resultDownload}
        />
      </div>
      {downloadError && <p className={styles.downloadError} role="alert">{downloadError}</p>}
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
  mode,
  grouping,
  onGroupCommits,
  onSelectCommit,
  canGroupCommits,
  format,
  setFormat,
}) {
  const { record, busy, compare } = useCommitComparison();
  const panelId = useId();
  const heading = useRef(null);
  const [downloadError, setDownloadError] = useState("");
  const hint = reason || (busy ? "A comparison is in progress." : "");
  const canDownload = grouping?.status === "complete" && record?.status === "complete";
  const downloadHint = canDownload
    ? ""
    : grouping?.status === "complete"
      ? "Complete a comparison to enable the Word download."
      : record?.status === "complete"
        ? "Complete commit grouping to enable the Word download."
        : "Complete commit grouping and comparison to enable the Word download.";

  function run() {
    if (hint) return;

    compare(jobId, pair[0].position, pair[1].position);
    requestAnimationFrame(() => heading.current?.focus());
  }

  async function handleDownload() {
    setDownloadError("");
    try {
      const { downloadAiResponses } = await import("../../utils/downloadAiResponses.js");
      await downloadAiResponses({ grouping, comparison: record, pair, pagePath });
    } catch (error) {
      setDownloadError(
        error instanceof Error ? error.message : "Could not create the Word document.",
      );
    }
  }

  return (
    <>
      <div className={styles.actions} data-html2canvas-ignore="true">
        {mode === "compare" && (
          <button
            type="button"
            className={styles.tool}
            disabled={Boolean(hint)}
            aria-describedby={hint ? `${panelId}-hint` : undefined}
            onClick={run}
          >
            Compare these two commits
          </button>
        )}
        {mode === "compare" && hint && (
          <p id={`${panelId}-hint`} className={styles.hint}>{hint}</p>
        )}
        {mode === "standard" && (
          <>
            <button
              type="button"
              className={styles.tool}
              disabled={!canGroupCommits || grouping?.status === "loading"}
              onClick={onGroupCommits}
            >
              {grouping?.status === "loading" ? "Grouping commits…" : "Group commits with AI"}
            </button>
            {grouping?.status === "error" && (
              <p className={styles.hint} role="alert">{grouping.message}</p>
            )}
          </>
        )}
      </div>

      {mode === "standard" && grouping?.status === "complete" && (
        <GroupingResults
          groups={grouping.groups}
          onSelectCommit={onSelectCommit}
          canDownload={canDownload}
          downloadHint={downloadHint}
          onDownload={handleDownload}
          downloadError={downloadError}
        />
      )}

      {mode === "compare" && record && (
        <section
          className={styles.observations}
          aria-labelledby={`${panelId}-title`}
          data-html2canvas-ignore="true"
        >
          <div className={styles.resultTitle}>
            <h2 id={`${panelId}-title`} ref={heading} tabIndex={-1}>
              Observations from compare
            </h2>
            <DownloadButton
              label={canDownload ? "Download both AI responses as a Word document" : downloadHint}
              onClick={handleDownload}
              disabled={!canDownload}
              className={styles.resultDownload}
            />
          </div>
          {downloadError && <p className={styles.downloadError} role="alert">{downloadError}</p>}
          <p className={styles.meta}>
            <code>{pair[0].sha.slice(0, 7)} → {pair[1].sha.slice(0, 7)}</code>
            {pagePath && <> · <code>{pagePath}</code></>}
          </p>

          <fieldset className={styles.formatOptions}>
            <legend>Display format</legend>
            <label>
              <input
                type="radio"
                name={`${panelId}-format`}
                value="table"
                checked={format === "table"}
                onChange={() => setFormat("table")}
              />
              Comparison table
            </label>
            <label>
              <input
                type="radio"
                name={`${panelId}-format`}
                value="paragraph"
                checked={format === "paragraph"}
                onChange={() => setFormat("paragraph")}
              />
              Paragraph form
            </label>
          </fieldset>

          <div aria-live="polite">
            {busy && (
              <p>{record.status === "queued" ? "Comparison queued…" : "Comparing screenshots…"}</p>
            )}
            {record.status === "complete" && <Findings result={record.result} format={format} />}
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
  const [format, setFormat] = useState("table");

  // The backend uses the lower capture position as "before", even if picked second.
  const pair = commits.filter(Boolean).sort((a, b) => a.position - b.position);
  const reason = disabledReason(pair);
  const key = [jobId, ...pair.map((commit) => commit.position), Boolean(reason)].join("/");

  return (
    <PairTools
      key={key}
      jobId={jobId}
      pagePath={pagePath}
      pair={pair}
      reason={reason}
      mode={mode}
      grouping={grouping}
      onGroupCommits={onGroupCommits}
      onSelectCommit={onSelectCommit}
      canGroupCommits={commits.some(Boolean)}
      format={format}
      setFormat={setFormat}
    />
  );
}