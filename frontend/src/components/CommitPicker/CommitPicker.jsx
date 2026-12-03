import { formatDate } from "../../utils/format.js";
import { MAX_COMMITS, MIN_COMMITS } from "../../utils/commits.js";
import Spinner from "../Spinner/Spinner.jsx";
import styles from "./CommitPicker.module.css";

/** Controlled checklist; selection is limited to MIN_COMMITS..MAX_COMMITS. */
const CommitPicker = ({
  commits,
  selectedIds,
  onChange,
  disabled = false,
  onAiSelect,
  onUndoAiSelection,
  aiSelectionPending = false,
  loading = false,
}) => {
  const count = selectedIds.length;
  const selectionLimit = Math.min(MAX_COMMITS, commits.length);
  const atMax = count >= selectionLimit;

  const toggle = (id) =>
    onChange(selectedIds.includes(id) ? selectedIds.filter((x) => x !== id) : [...selectedIds, id]);

  return (
    <fieldset className={styles.fieldset} aria-busy={loading || undefined}>
      <legend className={styles.legend}>Commits Included</legend>
      {!aiSelectionPending && !loading && (
        <p className={`${styles.count} ${count < MIN_COMMITS ? styles.countError : ""}`} aria-live="polite">
          {count} of {selectionLimit} selected{count < MIN_COMMITS ? " — select at least one" : ""}
        </p>
      )}
      {onAiSelect && (
        <button
          type="button"
          className={styles.aiButton}
          onClick={onAiSelect}
          disabled={disabled}
        >
          <svg className={styles.sparkle} viewBox="0 0 24 24" aria-hidden="true">
            <path
              fill="currentColor"
              d="M12 4C13.3 9.4 14.6 10.7 20 12c-5.4 1.3-6.7 2.6-8 8-1.3-5.4-2.6-6.7-8-8 5.4-1.3 6.7-2.6 8-8Z"
            />
          </svg>
          AI Auto Select
        </button>
      )}
      {onUndoAiSelection && (
        <button
          type="button"
          className={styles.undoButton}
          onClick={onUndoAiSelection}
        >
          Undo AI selection and edit manually
        </button>
      )}
      <div className={styles.listContainer}>
        <ul className={`${styles.list} ${loading ? styles.listLoading : ""}`}>
          {aiSelectionPending ? (
            <li className={styles.empty}>
              AI will select up to 10 commits changed on this page after you create the project.
            </li>
          ) : commits.length === 0 ? (
            <li className={styles.empty}>No commits changed this page.</li>
          ) : (
            commits.map((c) => {
              const checked = selectedIds.includes(c.id);
              return (
                <li key={c.id}>
                  <label className={`${styles.row} ${disabled ? styles.rowDisabled : ""}`}>
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={disabled || (!checked && atMax)}
                      onChange={() => toggle(c.id)}
                    />
                    <span className={styles.message}>{c.message}</span>
                    <span className={styles.meta}>{c.sha.slice(0, 7)} · {formatDate(c.date)}</span>
                  </label>
                </li>
              );
            })
          )}
        </ul>
        {loading && (
          <div className={styles.loadingOverlay}>
            <Spinner size={40} label="Loading commits for selected page" />
          </div>
        )}
      </div>
    </fieldset>
  );
};

export default CommitPicker;
