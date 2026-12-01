/* Tiny in-memory cache for Learn view data. No persistence, no PII. */
(function (root) {
  class ParlezCache {
    constructor(options = {}) {
      this.now = options.now || Date.now;
      this.ttl = options.ttl || 15000;
      this.courses = new Map();
      this.progress = null;
      this.rewards = null;
    }

    setCourse(level, data) {
      this.courses.set(level, { data, at: this.now() });
    }

    getCourse(level) {
      const entry = this.courses.get(level);
      if (!entry) return null;
      if (this.now() - entry.at > this.ttl) {
        this.courses.delete(level);
        return null;
      }
      return entry.data;
    }

    setProgress(data) {
      this.progress = { data, at: this.now() };
    }

    getProgress() {
      if (!this.progress) return null;
      if (this.now() - this.progress.at > this.ttl) {
        this.progress = null;
        return null;
      }
      return this.progress.data;
    }

    invalidateProgress() {
      this.progress = null;
    }

    setRewards(data) {
      this.rewards = { data, at: this.now() };
    }

    getRewards() {
      if (!this.rewards) return null;
      if (this.now() - this.rewards.at > this.ttl) {
        this.rewards = null;
        return null;
      }
      return this.rewards.data;
    }

    invalidateRewards() {
      this.rewards = null;
    }
  }

  root.ParlezCache = ParlezCache;
  if (typeof module !== 'undefined' && module.exports) module.exports = { ParlezCache };
})(typeof globalThis !== 'undefined' ? globalThis : this);
