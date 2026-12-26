/**
 * Debounced autosave that never loses or reorders edits.
 * - Saves run one at a time, so an older save can never overwrite a newer one.
 * - flush() sends a pending edit immediately (before export, on tab switch or page close).
 */
export class Autosaver<T, R> {
  private pending: { value: T } | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private running: Promise<void> | null = null;
  private failure: unknown = null;

  private readonly save: (value: T) => Promise<R>;
  private readonly onSaved: (result: R, latest: boolean) => void;
  private readonly onError: (error: unknown) => void;
  private readonly delay: number;

  /** In `onSaved`, `latest` is false when a newer edit is already waiting. */
  constructor(
    save: (value: T) => Promise<R>,
    onSaved: (result: R, latest: boolean) => void,
    onError: (error: unknown) => void,
    delay = 500,
  ) {
    this.save = save;
    this.onSaved = onSaved;
    this.onError = onError;
    this.delay = delay;
  }

  schedule(value: T) {
    this.pending = { value };
    if (this.timer) clearTimeout(this.timer);
    this.timer = setTimeout(() => void this.run(), this.delay);
  }

  /** Resolves when everything is saved; rejects if the last save failed. */
  async flush(): Promise<void> {
    await this.run();
    if (this.failure) throw this.failure;
  }

  private run(): Promise<void> {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    this.running ??= this.drain().finally(() => {
      this.running = null;
    });
    return this.running;
  }

  private async drain() {
    while (this.pending) {
      const { value } = this.pending;
      this.pending = null;
      try {
        const result = await this.save(value);
        this.failure = null;
        this.onSaved(result, this.pending === null);
      } catch (error) {
        this.failure = error;
        if (this.pending) continue; // a newer edit supersedes the failed one
        this.pending = { value }; // keep it, so the next edit or flush retries
        this.onError(error);
        return;
      }
    }
  }
}
