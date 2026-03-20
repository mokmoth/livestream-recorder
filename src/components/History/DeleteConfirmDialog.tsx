import { useState, useCallback } from 'react'
import { deleteSession } from '../../lib/api'

interface DeleteConfirmDialogProps {
  sessionName: string
  dirName: string
  onClose: () => void
  onDeleted: () => void
}

export default function DeleteConfirmDialog({
  sessionName,
  dirName,
  onClose,
  onDeleted,
}: DeleteConfirmDialogProps) {
  const [isDeleting, setIsDeleting] = useState(false)

  const handleDelete = useCallback(async () => {
    setIsDeleting(true)
    try {
      await deleteSession(dirName)
      onDeleted()
    } catch (error) {
      console.error('Failed to delete session:', error)
    } finally {
      setIsDeleting(false)
    }
  }, [dirName, onDeleted])

  return (
    <div
      data-testid="delete-confirm-dialog"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60"
      onClick={onClose}
    >
      <div
        className="w-full max-w-sm rounded-lg border border-gray-700 bg-gray-900 p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <h3 className="text-lg font-semibold text-gray-100 mb-2">
          Are you sure?
        </h3>
        <p className="text-sm text-gray-400 mb-6">
          This will permanently delete session{' '}
          <span className="text-gray-200 font-medium">{sessionName}</span> and
          all its data.
        </p>
        <div className="flex justify-end gap-3">
          <button
            onClick={onClose}
            disabled={isDeleting}
            className="rounded-md border border-gray-600 bg-gray-800 px-4 py-2 text-sm text-gray-300 hover:bg-gray-700"
          >
            Cancel
          </button>
          <button
            data-testid="confirm-delete-btn"
            onClick={handleDelete}
            disabled={isDeleting}
            className="rounded-md bg-red-600 px-4 py-2 text-sm text-white hover:bg-red-500 disabled:opacity-50"
          >
            {isDeleting ? 'Deleting...' : 'Delete'}
          </button>
        </div>
      </div>
    </div>
  )
}
