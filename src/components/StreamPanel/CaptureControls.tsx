import { useState, useCallback } from 'react'
import { useQuery } from '@tanstack/react-query'
import { WebviewWindow } from '@tauri-apps/api/webviewWindow'
import { listen } from '@tauri-apps/api/event'
import { useSessionStore } from '../../stores/sessionStore'
import { startSession, stopSession, fetchAudioDevices, fetchStoragePath, setStoragePath as setStoragePathApi } from '../../lib/api'
import type { RegionCoords } from '../../stores/sessionStore'

const FPS_OPTIONS = [5, 15, 30] as const

const DEFAULT_TEMPLATES: Record<string, string> = {
  ecommerce: `你是一个电商直播内容分析专家。请分析以下直播片段，重点提取：
- 商品名称和描述
- 价格信息（原价、促销价、优惠幅度）
- 卖点和推荐理由
- 促销活动和限时优惠
- 商品对比信息

请用JSON格式返回分析结果。`,
  education: `你是一个知识类内容分析专家。请分析以下直播/讲座片段，重点提取：
- 核心知识点和概念
- 主要论点和论据
- 引用的数据、案例或参考资料
- 问答互动内容
- 总结和要点归纳

请用JSON格式返回分析结果。`,
  general: `你是一个直播内容分析专家。请分析以下直播片段，提取所有有价值的信息，包括：
- 关键内容摘要
- 重要信息点（人物、事件、数据、观点等）
- 值得关注的时间节点和事件

请用JSON格式返回分析结果。`,
}

const TEMPLATE_LABELS: Record<string, string> = {
  ecommerce: '电商直播',
  education: '知识教育',
  general: '通用',
}

function PromptTemplateEditor({
  templates,
  onSave,
}: {
  templates: Record<string, string>
  onSave: (t: Record<string, string>) => void
}) {
  const [editingKey, setEditingKey] = useState<string>('ecommerce')
  const currentValue = templates[editingKey] || DEFAULT_TEMPLATES[editingKey] || ''

  return (
    <div className="mt-2 p-2 bg-gray-800 rounded-md border border-gray-700">
      <div className="flex gap-1 mb-1">
        {Object.keys(DEFAULT_TEMPLATES).map((key) => (
          <button
            key={key}
            onClick={() => setEditingKey(key)}
            className={`px-2 py-0.5 text-xs rounded transition-colors ${
              editingKey === key
                ? 'bg-blue-600 text-white'
                : 'bg-gray-700 text-gray-400 hover:text-gray-200'
            }`}
          >
            {TEMPLATE_LABELS[key]}
          </button>
        ))}
      </div>
      <textarea
        value={currentValue}
        onChange={(e) => onSave({ ...templates, [editingKey]: e.target.value })}
        rows={5}
        className="w-full px-2 py-1.5 text-xs bg-gray-900 text-gray-200 rounded border border-gray-600 focus:outline-none focus:border-blue-500 resize-none font-mono"
      />
      <button
        onClick={() => {
          const updated = { ...templates }
          delete updated[editingKey]
          onSave(updated)
        }}
        className="mt-1 text-xs text-gray-500 hover:text-gray-300 transition-colors"
      >
        恢复默认
      </button>
    </div>
  )
}

interface CaptureControlsProps {
  isRecording: boolean
}

export default function CaptureControls({ isRecording }: CaptureControlsProps) {
  const { region, sessionId, fps, alias, enableAnalysis, apiBaseUrl, apiModel, apiKey, asrAppKey, asrAccessKey, asrMode, whisperModel, danmakuRegion, audioDeviceIndex,
          contentType, customPrompt, autoAnalyze, promptTemplates,
          setRegion, setSessionId, setFps, setAlias, setEnableAnalysis, setApiBaseUrl, setApiModel, setApiKey, setAsrAppKey, setAsrAccessKey, setAsrMode, setWhisperModel, setAudioDeviceIndex,
          setContentType, setCustomPrompt, setAutoAnalyze, setPromptTemplates } =
    useSessionStore()
  const { data: audioDevices } = useQuery({
    queryKey: ['audio-devices'],
    queryFn: fetchAudioDevices,
    staleTime: 30000,
    retry: 2,
  })
  const { data: storageInfo, refetch: refetchStorage } = useQuery({
    queryKey: ['storage-path'],
    queryFn: fetchStoragePath,
    staleTime: 60000,
    retry: 1,
  })
  const [isStarting, setIsStarting] = useState(false)
  const [showTemplateEditor, setShowTemplateEditor] = useState(false)
  const [isStopping, setIsStopping] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const openRegionSelector = useCallback(async () => {
    try {
      // Close any leftover region-selector window from a previous attempt
      try {
        const existing = await WebviewWindow.getByLabel('region-selector')
        if (existing) await existing.close()
      } catch {
        // Window doesn't exist — expected
      }

      const unlisten = await listen<RegionCoords>('region:selected', (event) => {
        setRegion(event.payload)
        unlisten()
      })

      const overlay = new WebviewWindow('region-selector', {
        url: '/region-selector',
        transparent: true,
        decorations: false,
        alwaysOnTop: true,
        skipTaskbar: true,
        x: 0,
        y: 0,
        width: window.screen.width,
        height: window.screen.height,
      })

      overlay.once('tauri://created', async () => {
        try {
          await overlay.setFocus()
        } catch (e) {
          console.warn('setFocus failed:', e)
        }
      })

      overlay.once('tauri://error', (e) => {
        console.error('region-selector window error:', e)
        setError(`打开区域选择器失败: ${JSON.stringify(e)}`)
        unlisten()
      })
    } catch (err) {
      setError(
        `无法打开区域选择器: ${err instanceof Error ? err.message : String(err)}`
      )
    }
  }, [setRegion])

  const spawnBorderWindow = useCallback(
    (captureRegion: RegionCoords) => {
      try {
        const win = new WebviewWindow('recording-border', {
          url: '/recording-border',
          transparent: true,
          decorations: false,
          alwaysOnTop: true,
          skipTaskbar: true,
          x: captureRegion.x,
          y: captureRegion.y,
          width: captureRegion.width,
          height: captureRegion.height,
        })

        // Ignore cursor events so the border is fully click-through
        win.once('tauri://created', () => {
          void win.setIgnoreCursorEvents(true)
        })
      } catch {
        // Border is cosmetic — log but don't block recording
      }
    },
    []
  )

  const closeBorderWindow = useCallback(async () => {
    try {
      const win = await WebviewWindow.getByLabel('recording-border')
      await win?.close()
    } catch {
      // Window may already be closed
    }
  }, [])

  const handleStart = useCallback(async () => {
    if (!region) return
    setError(null)
    setIsStarting(true)
    try {
      const response = await startSession({
        region,
        fps,
        alias: alias || undefined,
        enable_analysis: enableAnalysis,
        api_base_url: apiBaseUrl || undefined,
        api_model: apiModel || undefined,
        api_key: apiKey || undefined,
        danmaku_region: danmakuRegion ? {
          left: danmakuRegion.x,
          top: danmakuRegion.y,
          width: danmakuRegion.width,
          height: danmakuRegion.height,
        } : undefined,
        asr_app_key: asrAppKey || undefined,
        asr_access_key: asrAccessKey || undefined,
        asr_mode: asrMode,
        whisper_model: whisperModel,
        audio_device_index: audioDeviceIndex,
        content_type: contentType,
        custom_prompt: customPrompt,
        auto_analyze: autoAnalyze,
      })
      setSessionId(response.session_id)
      spawnBorderWindow(region)
    } catch (err) {
      setError(`启动失败: ${err instanceof Error ? err.message : String(err)}`)
    } finally {
      setIsStarting(false)
    }
  }, [region, fps, alias, enableAnalysis, apiBaseUrl, apiModel, apiKey, asrAppKey, asrAccessKey, asrMode, whisperModel, danmakuRegion, audioDeviceIndex, contentType, customPrompt, autoAnalyze, setSessionId, spawnBorderWindow])

  const handleStop = useCallback(async () => {
    if (!sessionId) return
    setError(null)
    setIsStopping(true)
    // Close border window immediately for responsive UX
    await closeBorderWindow()
    try {
      await stopSession(sessionId)
      setSessionId(null)
    } catch (err) {
      setError(`停止失败: ${err instanceof Error ? err.message : String(err)}`)
    } finally {
      setIsStopping(false)
    }
  }, [sessionId, setSessionId, closeBorderWindow])

  return (
    <div className="flex flex-col gap-3">
      {/* Storage path config */}
      {!isRecording && (
        <div className="flex flex-col gap-1">
          <div className="flex items-center justify-between">
            <p className="text-xs text-gray-500">
              存储路径 {storageInfo ? `(剩余 ${storageInfo.free_gb} GB)` : ''}
            </p>
            <div className="flex gap-2">
              <button
                onClick={async () => {
                  try {
                    const { open } = await import('@tauri-apps/plugin-dialog')
                    const selected = await open({ directory: true, title: '选择录制存储目录' })
                    if (selected) {
                      await setStoragePathApi(selected as string)
                      refetchStorage()
                    }
                  } catch (e) {
                    setError(`路径设置失败: ${e instanceof Error ? e.message : String(e)}`)
                  }
                }}
                className="px-2 py-0.5 text-xs text-blue-400 hover:text-blue-300 transition-colors"
              >
                更改目录
              </button>
              <button
                onClick={async () => {
                  try {
                    await setStoragePathApi('')
                    refetchStorage()
                  } catch (e) {
                    setError(`重置失败: ${e instanceof Error ? e.message : String(e)}`)
                  }
                }}
                className="px-2 py-0.5 text-xs text-gray-500 hover:text-gray-300 transition-colors"
              >
                重置
              </button>
            </div>
          </div>
          <p className="text-xs text-gray-400 truncate" title={storageInfo?.path}>
            {storageInfo?.path || '加载中...'}
          </p>
        </div>
      )}

      {/* Region selector and FPS row */}
      <div className="flex items-center gap-2">
        <button
          onClick={openRegionSelector}
          disabled={isRecording}
          className="px-3 py-1.5 text-sm bg-gray-700 hover:bg-gray-600 disabled:opacity-50 disabled:cursor-not-allowed text-gray-100 rounded-md transition-colors"
        >
          选择区域
        </button>

        <select
          value={fps}
          onChange={(e) => setFps(Number(e.target.value))}
          disabled={isRecording}
          className="px-2 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {FPS_OPTIONS.map((f) => (
            <option key={f} value={f}>
              {f} FPS
            </option>
          ))}
        </select>
      </div>

      {/* Alias input */}
      {!isRecording && (
        <input
          type="text"
          placeholder="录制别名（可选）"
          value={alias}
          onChange={(e) => setAlias(e.target.value)}
          className="px-3 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 placeholder-gray-500 focus:outline-none focus:border-blue-500"
        />
      )}

      {/* Audio device selector */}
      {!isRecording && (
        <div className="flex flex-col gap-1">
          <select
            value={audioDeviceIndex}
            onChange={(e) => setAudioDeviceIndex(Number(e.target.value))}
            className="px-2 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600"
          >
            {audioDevices && audioDevices.length > 0 ? (
              audioDevices.map((d) => (
                <option key={d.index} value={d.index}>
                  音频设备: {d.name}
                </option>
              ))
            ) : (
              <option value={0}>默认音频设备</option>
            )}
          </select>
        </div>
      )}

      {/* Analysis settings — only when not recording */}
      {!isRecording && (
        <div className="flex flex-col gap-2">
          <label className="flex items-center gap-2 text-sm text-gray-300">
            <input
              type="checkbox"
              checked={enableAnalysis}
              onChange={(e) => setEnableAnalysis(e.target.checked)}
              className="rounded border-gray-600 bg-gray-700"
            />
            启用内容分析
          </label>

          {enableAnalysis && (
            <>
              <input
                type="text"
                placeholder="API Base URL"
                value={apiBaseUrl}
                onChange={(e) => setApiBaseUrl(e.target.value)}
                className="px-3 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 placeholder-gray-500 focus:outline-none focus:border-blue-500"
              />
              <input
                type="text"
                placeholder="模型名称 (如 doubao-seed-2.0-pro)"
                value={apiModel}
                onChange={(e) => setApiModel(e.target.value)}
                className="px-3 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 placeholder-gray-500 focus:outline-none focus:border-blue-500"
              />
              <input
                type="password"
                placeholder="API Key"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                className="px-3 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 placeholder-gray-500 focus:outline-none focus:border-blue-500"
              />
              <div className="border-t border-gray-700 pt-2 mt-2">
                <p className="text-xs text-gray-500 mb-1">语音识别 (ASR) 配置</p>
                <select
                  value={asrMode}
                  onChange={(e) => setAsrMode(e.target.value)}
                  className="px-2 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 w-full"
                >
                  <option value="auto">自动 (云端优先，本地兜底)</option>
                  <option value="cloud">仅云端 (豆包 ASR)</option>
                  <option value="local">仅本地 (Whisper)</option>
                </select>

                {asrMode !== 'local' && (
                  <>
                    <input
                      type="text"
                      placeholder="ASR App Key (火山引擎 App ID)"
                      value={asrAppKey}
                      onChange={(e) => setAsrAppKey(e.target.value)}
                      className="mt-1 px-3 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 placeholder-gray-500 focus:outline-none focus:border-blue-500 w-full"
                    />
                    <input
                      type="password"
                      placeholder="ASR Access Key (火山引擎 Access Token)"
                      value={asrAccessKey}
                      onChange={(e) => setAsrAccessKey(e.target.value)}
                      className="mt-1 px-3 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 placeholder-gray-500 focus:outline-none focus:border-blue-500 w-full"
                    />
                  </>
                )}

                {asrMode !== 'cloud' && (
                  <select
                    value={whisperModel}
                    onChange={(e) => setWhisperModel(e.target.value)}
                    className="mt-1 px-2 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 w-full"
                  >
                    <option value="tiny">Whisper tiny (最快，准确度低)</option>
                    <option value="base">Whisper base (推荐)</option>
                    <option value="small">Whisper small (较慢，准确度高)</option>
                    <option value="medium">Whisper medium (慢，准确度更高)</option>
                    <option value="large-v3">Whisper large-v3 (最慢，最准确)</option>
                  </select>
                )}
              </div>

              {/* Content analysis settings */}
              <div className="border-t border-gray-700 pt-2 mt-2">
                <p className="text-xs text-gray-500 mb-1">内容分析配置</p>

                <select
                  value={contentType}
                  onChange={(e) => setContentType(e.target.value)}
                  className="px-2 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 w-full"
                >
                  <option value="auto">自动识别内容类型</option>
                  <option value="ecommerce">电商直播</option>
                  <option value="education">知识教育</option>
                  <option value="custom">自定义</option>
                </select>

                <textarea
                  placeholder="自定义分析提示词（可选，如：重点关注价格变化和促销力度）"
                  value={customPrompt}
                  onChange={(e) => setCustomPrompt(e.target.value)}
                  rows={2}
                  className="mt-1 px-3 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 placeholder-gray-500 focus:outline-none focus:border-blue-500 w-full resize-none"
                />

                <div className="flex items-center justify-between mt-1">
                  <label className="flex items-center gap-2 text-sm text-gray-300">
                    <input
                      type="checkbox"
                      checked={autoAnalyze}
                      onChange={(e) => setAutoAnalyze(e.target.checked)}
                      className="rounded border-gray-600 bg-gray-700"
                    />
                    录制结束后自动分析
                  </label>
                  <button
                    onClick={() => setShowTemplateEditor(!showTemplateEditor)}
                    className="text-xs text-blue-400 hover:text-blue-300 transition-colors"
                  >
                    {showTemplateEditor ? '收起模板' : '编辑分析模板'}
                  </button>
                </div>

                {showTemplateEditor && (
                  <PromptTemplateEditor
                    templates={promptTemplates}
                    onSave={setPromptTemplates}
                  />
                )}
              </div>
            </>
          )}
        </div>
      )}

      {/* Start / Stop buttons */}
      <div className="flex gap-2">
        {!isRecording && (
          <button
            onClick={handleStart}
            disabled={!region || isStarting}
            className="px-4 py-2 text-sm font-medium bg-blue-600 hover:bg-blue-500 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-md transition-colors"
          >
            {isStarting ? '启动中...' : '开始录制'}
          </button>
        )}

        {isRecording && (
          <button
            onClick={handleStop}
            disabled={isStopping}
            className="px-4 py-2 text-sm font-medium bg-red-600 hover:bg-red-500 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-md transition-colors"
          >
            {isStopping ? '停止中...' : '停止录制'}
          </button>
        )}
      </div>

      {/* Error message */}
      {error && (
        <p className="text-xs text-red-400">{error}</p>
      )}
    </div>
  )
}
