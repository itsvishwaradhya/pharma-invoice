// Keeps non-serializable browser File objects outside the Redux store.
const fileRegistry = new Map<number, File>()

export function registerFile(invoiceId: number, file: File): void {
  fileRegistry.set(invoiceId, file)
}

export function getRegisteredFile(invoiceId: number): File | undefined {
  return fileRegistry.get(invoiceId)
}

export function unregisterFile(invoiceId: number): void {
  fileRegistry.delete(invoiceId)
}

export function clearRegisteredFiles(): void {
  fileRegistry.clear()
}
