import { useState, useRef, useCallback, useEffect, forwardRef, useImperativeHandle } from 'react'

export interface VideoPlayerHandle {
  seekTo: (seconds: number) => void
  getCurrentTime: () => number
}

interface VideoPlayerProps {
  videoUrls: string[]  // Array of segment URLs (can be 1 for single-file)
  audioUrl?: string
  onTimeUpdate?: (currentTime: number) => void
}

const VideoPlayer = forwardRef<VideoPlayerHandle, VideoPlayerProps>(
  ({ videoUrls, audioUrl, onTimeUpdate }, ref) => {
    const videoRef = useRef<HTMLVideoElement>(null)
    const audioRef = useRef<HTMLAudioElement>(null)
    const [currentIndex, setCurrentIndex] = useState(0)
    const durationsRef = useRef<number[]>([])

    const getGlobalTime = useCallback(() => {
      const prevDuration = durationsRef.current.slice(0, currentIndex).reduce((a, b) => a + (b || 0), 0)
      return prevDuration + (videoRef.current?.currentTime ?? 0)
    }, [currentIndex])

    useImperativeHandle(ref, () => ({
      seekTo: (globalSeconds: number) => {
        let accumulated = 0
        for (let i = 0; i < durationsRef.current.length; i++) {
          const dur = durationsRef.current[i] || 0
          if (globalSeconds < accumulated + dur || i === durationsRef.current.length - 1) {
            if (i !== currentIndex) setCurrentIndex(i)
            if (videoRef.current) videoRef.current.currentTime = globalSeconds - accumulated
            if (audioRef.current) audioRef.current.currentTime = globalSeconds
            return
          }
          accumulated += dur
        }
      },
      getCurrentTime: () => getGlobalTime(),
    }), [currentIndex, getGlobalTime])

    const handleMetadata = useCallback(() => {
      if (videoRef.current) {
        durationsRef.current[currentIndex] = videoRef.current.duration
      }
    }, [currentIndex])

    const handleEnded = useCallback(() => {
      if (currentIndex < videoUrls.length - 1) {
        setCurrentIndex(currentIndex + 1)
      }
    }, [currentIndex, videoUrls.length])

    const handleTimeUpdate = useCallback(() => {
      if (videoRef.current && onTimeUpdate) {
        onTimeUpdate(getGlobalTime())
      }
    }, [onTimeUpdate, getGlobalTime])

    // Update video src when index changes
    useEffect(() => {
      if (videoRef.current && videoUrls[currentIndex]) {
        videoRef.current.src = videoUrls[currentIndex]
        videoRef.current.load()
      }
    }, [currentIndex, videoUrls])

    // Sync audio with video: play/pause/seek
    useEffect(() => {
      const video = videoRef.current
      const audio = audioRef.current
      if (!video || !audio) return

      const onPlay = () => { audio.currentTime = video.currentTime; audio.play() }
      const onPause = () => { audio.pause() }
      const onSeeked = () => { audio.currentTime = video.currentTime }

      video.addEventListener('play', onPlay)
      video.addEventListener('pause', onPause)
      video.addEventListener('seeked', onSeeked)

      return () => {
        video.removeEventListener('play', onPlay)
        video.removeEventListener('pause', onPause)
        video.removeEventListener('seeked', onSeeked)
      }
    }, [audioUrl])

    const currentUrl = videoUrls[currentIndex]

    return (
      <div className="w-full bg-black rounded-lg overflow-hidden">
        <video
          ref={videoRef}
          src={currentUrl}
          controls
          onTimeUpdate={handleTimeUpdate}
          onLoadedMetadata={handleMetadata}
          onEnded={handleEnded}
          className="w-full max-h-[50vh] object-contain"
        >
          视频加载失败
        </video>
        {videoUrls.length > 1 && (
          <div className="flex gap-1 p-2 bg-gray-900">
            {videoUrls.map((_, i) => (
              <button
                key={i}
                onClick={() => setCurrentIndex(i)}
                className={`px-2 py-1 text-xs rounded transition-colors ${
                  i === currentIndex
                    ? 'bg-blue-600 text-white'
                    : 'bg-gray-700 hover:bg-gray-600 text-gray-300'
                }`}
              >
                片段 {i + 1}
              </button>
            ))}
          </div>
        )}
        {audioUrl && (
          <audio ref={audioRef} src={audioUrl} preload="auto" />
        )}
      </div>
    )
  }
)

VideoPlayer.displayName = 'VideoPlayer'
export default VideoPlayer
