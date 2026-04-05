import { useState, useRef, useCallback, useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSessionStore } from '../../stores/sessionStore'
import { fetchRecordingDetail, getSegmentUrl, getAudioUrl } from '../../lib/api'
import VideoPlayer, { type VideoPlayerHandle } from './VideoPlayer'
import Timeline from './Timeline'

export default function SessionDetail({ dirName, seekTo }: { dirName: string; seekTo?: number }) {
  const navigateTo = useSessionStore((s) => s.navigateTo)
  const playerRef = useRef<VideoPlayerHandle>(null)
  const [currentTime, setCurrentTime] = useState(0)

  const { data: detail, isLoading, error } = useQuery({
    queryKey: ['recording-detail', dirName],
    queryFn: () => fetchRecordingDetail(dirName),
  })

  const handleSeek = useCallback((seconds: number) => {
    playerRef.current?.seekTo(seconds)
  }, [])

  const handleTimeUpdate = useCallback((time: number) => {
    setCurrentTime(time)
  }, [])

  useEffect(() => {
    if (seekTo != null && detail && playerRef.current) {
      playerRef.current.seekTo(seekTo)
    }
  }, [seekTo, detail])

  return (
    <main className="min-h-screen bg-gray-950 text-gray-100">
      <header className="border-b border-gray-800 px-6 py-3 flex items-center gap-3">
        <button
          onClick={() => navigateTo('main')}
          className="px-3 py-1 text-sm bg-gray-700 hover:bg-gray-600 text-gray-300 rounded transition-colors"
        >
          返回
        </button>
        <h1 className="text-base font-semibold tracking-tight">{dirName}</h1>
      </header>

      {isLoading && <p className="p-6 text-gray-500">加载中...</p>}
      {error && <p className="p-6 text-red-400">加载失败: {error.message}</p>}

      {detail && (
        <div className="flex flex-col">
          <div className="p-4 pb-0">
            {(() => {
              const videoUrls = detail.video_segments?.length
                ? detail.video_segments.map(f => getSegmentUrl(dirName, f))
                : []
              return videoUrls.length > 0 ? (
                <VideoPlayer
                  ref={playerRef}
                  videoUrls={videoUrls}
                  audioUrl={detail.audio_path ? getAudioUrl(dirName) : undefined}
                  onTimeUpdate={handleTimeUpdate}
                />
              ) : (
              <div className="w-full h-48 bg-gray-800 rounded-lg flex items-center justify-center">
                <p className="text-gray-500">视频文件不存在</p>
              </div>
            )
            })()}
          </div>

          <Timeline
            detail={detail}
            currentTime={currentTime}
            onSeek={handleSeek}
          />
        </div>
      )}
    </main>
  )
}
