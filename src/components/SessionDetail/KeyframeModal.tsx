interface KeyframeModalProps {
  imageUrl: string
  onClose: () => void
}

export default function KeyframeModal({ imageUrl, onClose }: KeyframeModalProps) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80"
      onClick={onClose}
    >
      <div className="relative max-w-[90vw] max-h-[90vh]" onClick={(e) => e.stopPropagation()}>
        <img src={imageUrl} className="max-w-full max-h-[90vh] object-contain rounded-lg" />
        <button
          onClick={onClose}
          className="absolute top-2 right-2 px-3 py-1 bg-gray-800/80 text-white rounded-md text-sm hover:bg-gray-700"
        >
          关闭
        </button>
      </div>
    </div>
  )
}
