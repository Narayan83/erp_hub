export function printDocumentImage(dataUrl: string, filename: string): void {
  try {
    const win = window.open('', '_blank')
    if (!win) return
    const name = filename || 'document'
    win.document.write(
      `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${name}</title>` +
        `<style>body{margin:0}img{display:block;max-width:100vw;max-height:100vh}</style></head>` +
        `<body onload="window.print();window.close()"><img src="${dataUrl}" alt="${name}"></body></html>`,
    )
    win.document.close()
  } catch {
    /* best-effort document print */
  }
}
