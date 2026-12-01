import { formatDate } from "../../utils/format.js";
import { MAX_COMMITS, MIN_COMMITS } from "../../utils/commits.js";
import styles from "./CommitPicker.module.css";

/** Controlled checklist; selection is limited to MIN_COMMITS..MAX_COMMITS. */
const CommitPicker = ({
  commits,
  selectedIds,
  onChange,
  disabled = false,
  onAiSelect,
  isAiSelecting = false,
  onUndoAiSelection,
}) => {
  const count = selectedIds.length;
  const atMax = count >= MAX_COMMITS;

  const toggle = (id) =>
    onChange(selectedIds.includes(id) ? selectedIds.filter((x) => x !== id) : [...selectedIds, id]);

  return (
    <fieldset className={styles.fieldset}>
      <legend className={styles.legend}>Commits Included</legend>
      <p className={`${styles.count} ${count < MIN_COMMITS ? styles.countError : ""}`} aria-live="polite">
        {count} of {MAX_COMMITS} selected{count < MIN_COMMITS ? " — select at least one" : ""}
      </p>
      {onAiSelect && (
        <button
          type="button"
          className={styles.aiButton}
          onClick={onAiSelect}
          disabled={disabled || isAiSelecting}
        >
          {isAiSelecting ? "Reviewing commit changes…" : "AI Auto Select"}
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
      <ul className={styles.list}>
        {commits.map((c) => {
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
        })}
      </ul>
    </fieldset>
  );
};

export default CommitPicker;
