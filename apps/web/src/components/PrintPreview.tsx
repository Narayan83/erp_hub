import { CorePrintPreview } from '../print/CorePrintPreview'

export type PrintPreviewProps = {
  title: string
  html: string
  onClose: () => void
}

export function PrintPreview({ title, html, onClose }: PrintPreviewProps) {
  return <CorePrintPreview title={title} html={html} onClose={onClose} />
}
