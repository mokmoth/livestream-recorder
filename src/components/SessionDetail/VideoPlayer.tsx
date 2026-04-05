import { useRef, useCallback, useEffect, forwardRef, useImperativeHandle } from 'react'

export interface VideoPlayerHandle {
  seekTo: (seconds: number) => void
  getCurrentTime: () => number
}

interface VideoPlayerProps {
  videoUrl: string
  audioUrl?: string
  onTimeUpdate?: (currentTime: number) => void
}

const VideoPlayer = forwardRef<VideoPlayerHandle, VideoPlayerProps>(
  ({ videoUrl, audioUrl, onTimeUpdate }, ref) => {
    const videoRef = useRef<HTMLVideoElement>(null)
    const audioRef = useRef<HTMLAudioElement>(null)

    useImperativeHandle(ref, () => ({
      seekTo: (seconds: number) => {
        if (videoRef.current) {
          videoRef.current.currentTime = seconds
        }
        if (audioRef.current) {
          audioRef.current.currentTime = seconds
        }
      },
      getCurrentTime: () => videoRef.current?.currentTime ?? 0,
    }))

    const handleTimeUpdate = useCallback(() => {
      if (videoRef.current && onTimeUpdate) {
        onTimeUpdate(videoRef.current.currentTime)
      }
    }, [onTimeUpdate])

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

    return (
      <div className="w-full bg-black rounded-lg overflow-hidden">
        <video
          ref={videoRef}
          src={videoUrl}
          controls
          onTimeUpdate={handleTimeUpdate}
          className="w-full max-h-[50vh] object-contain"
        >
          视频加载失败
        </video>
        {audioUrl && (
          <audio ref={audioRef} src={audioUrl} preload="auto" />
        )}
      </div>
    )
  }
)

VideoPlayer.displayName = 'VideoPlayer'
export default VideoPlayer
