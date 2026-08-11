const requests = new Map<string, Promise<unknown>>();

export function shareInFlight<T>(key: string, task: () => Promise<T>): Promise<T> {
  const existing = requests.get(key) as Promise<T> | undefined;
  if (existing) return existing;

  const current = task();
  requests.set(key, current);
  const clear = () => {
    if (requests.get(key) === current) requests.delete(key);
  };
  void current.then(clear, clear);
  return current;
}
