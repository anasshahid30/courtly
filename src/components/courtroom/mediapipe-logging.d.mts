export function withTFLiteInfoFiltered<T>(callback: () => T): T;
export function withTFLiteInfoFilteredAsync<T>(callback: () => Promise<T> | T): Promise<T>;
