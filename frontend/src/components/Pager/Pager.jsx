import styles from "./Pager.module.css";

/** Dot pagination. `page` is 0-based. */
const Pager = ({ pageCount, page, onChange }) => (
  <nav className={styles.pager} aria-label="Gallery pages">
    <button
      type="button"
      className={styles.control}
      aria-label="First page"
      onClick={() => onChange(0)}
      disabled={page === 0}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M4 5h2v14H4zM14 5l-7 7 7 7zM21 5l-7 7 7 7z" />
      </svg>
    </button>
    <button
      type="button"
      className={styles.control}
      aria-label="Previous page"
      onClick={() => onChange(page - 1)}
      disabled={page === 0}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="m16 5-8 7 8 7z" />
      </svg>
    </button>
    {Array.from({ length: pageCount }, (_, i) => (
      <button
        key={i}
        type="button"
        className={`${styles.dot} ${i === page ? styles.active : ""}`}
        aria-label={`Page ${i + 1}`}
        aria-current={i === page ? "page" : undefined}
        onClick={() => onChange(i)}
      />
    ))}
    <button
      type="button"
      className={styles.control}
      aria-label="Next page"
      onClick={() => onChange(page + 1)}
      disabled={page === pageCount - 1}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="m8 5 8 7-8 7z" />
      </svg>
    </button>
    <button
      type="button"
      className={styles.control}
      aria-label="Last page"
      onClick={() => onChange(pageCount - 1)}
      disabled={page === pageCount - 1}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M18 5h2v14h-2zM3 5l7 7-7 7zM10 5l7 7-7 7z" />
      </svg>
    </button>
  </nav>
);

export default Pager;
