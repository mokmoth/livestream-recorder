type StatusType = 'idle' | 'recording' | 'processing' | 'error'

interface StatusBadgeProps {
  status: StatusType
}

const STATUS_CONFIG: Record<
  StatusType,
  { label: string; className: string }
> = {
  idle: {
    label: '空闲',
    className:
      'inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-gray-700 text-gray-300',
  },
  recording: {
    label: '录制中',
    className:
      'inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-red-900 text-red-300 animate-pulse',
  },
  processing: {
    label: '处理中',
    className:
      'inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-yellow-900 text-yellow-300',
  },
  error: {
    label: '错误',
    className:
      'inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-red-900 text-red-400',
  },
}

export default function StatusBadge({ status }: StatusBadgeProps) {
  const config = STATUS_CONFIG[status]
  return (
    <span data-testid="status-badge" className={config.className}>
      {config.label}
    </span>
  )
}
