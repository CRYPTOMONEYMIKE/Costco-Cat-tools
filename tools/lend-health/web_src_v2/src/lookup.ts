export class LookupSequence {
  private current = 0;

  next(): number {
    this.current += 1;
    return this.current;
  }

  isCurrent(seq: number): boolean {
    return seq === this.current;
  }
}

