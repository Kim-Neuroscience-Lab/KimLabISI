import React, { useEffect, useState, useCallback } from 'react'
import { useWebGLFrameRenderer as useFrameRenderer } from '../../hooks/useWebGLFrameRenderer'
import { componentLogger } from '../../utils/logger'
import type { ISIMessage, ControlMessage, SyncMessage } from '../../types/ipc-messages'
import type { SharedMemoryFrameData } from '../../types/electron'
import type {
  SystemState,
  MonitorParameters,
  StimulusParameters,
  AcquisitionParameters
} from '../../types/shared'

interface StimulusPresentationViewportProps {
  className?: string
  stimulusParams?: StimulusParameters
  monitorParams?: MonitorParameters
  acquisitionParams?: AcquisitionParameters
  sendCommand?: (command: ISIMessage) => Promise<{ success: boolean; error?: string }>
  systemState?: SystemState
  lastMessage?: ControlMessage | SyncMessage | null
  isPresenting?: boolean
  onClose?: () => void
}

const StimulusPresentationViewport: React.FC<StimulusPresentationViewportProps> = ({
  className = '',
  stimulusParams,
  monitorParams,
  acquisitionParams,
  sendCommand,
  systemState,
  lastMessage,
  isPresenting = false,
  onClose
}) => {
  const [isPlayingStimulus, setIsPlayingStimulus] = useState(false)

  // Canvas-based frame rendering
  const { canvasRef, renderFrame } = useFrameRenderer()

  // Get baseline luminance from parameters (0.0-1.0 scale)
  const baselineLuminance = stimulusParams?.baseline_luminance ?? 0.5

  // Convert to RGB (0-255 scale) for CSS
  const baselineRGB = Math.round(baselineLuminance * 255)
  const baselineColor = `rgb(${baselineRGB}, ${baselineRGB}, ${baselineRGB})`

  // Listen for shared memory frame metadata from main process
  useEffect(() => {
    const handleSharedMemoryFrame = async (metadata: SharedMemoryFrameData) => {
      // Always render frames when they arrive - no gating on presentationEnabled
      // The backend controls when frames are published
      try {
        // Read actual frame data from shared memory using offset and size
        const frameDataBuffer = await window.electronAPI.readSharedMemoryFrame(
          metadata.offset_bytes,
          metadata.data_size_bytes,
          metadata.shm_path
        )

        // Combine metadata with frame data for rendering
        const completeFrameData = {
          ...metadata,
          frame_data: frameDataBuffer
        }

        renderFrame(completeFrameData)
        setIsPlayingStimulus(true)
      } catch (error) {
        // PERFORMANCE: Log frame read errors only on debug level
        // Avoid logging every frame - this is called 60+ times per second!
        // Only log to debug to keep performance clean in hot path
      }
    }

    let unsubscribe: (() => void) | undefined
    if (window.electronAPI?.onSharedMemoryFrame) {
      unsubscribe = window.electronAPI.onSharedMemoryFrame(handleSharedMemoryFrame)
    }

    return () => {
      unsubscribe?.()
    }
  }, [renderFrame])

  // Listen for stimulus playback state changes
  useEffect(() => {
    const handleSyncMessage = (message: any) => {
      if (message.type === 'presentation_stimulus_state') {
        // PERFORMANCE: Removed console.log from hot path
        // This was called every frame and caused measurable slowdown
        setIsPlayingStimulus(message.enabled)
      }
    }

    let unsubscribe: (() => void) | undefined
    if (window.electronAPI?.onSyncMessage) {
      unsubscribe = window.electronAPI.onSyncMessage(handleSyncMessage)
    }

    return () => {
      unsubscribe?.()
    }
  }, [])

  // Listen for stimulus presentation stop
  useEffect(() => {
    if (lastMessage?.type === 'stimulus_presentation_stop') {
      if (onClose) {
        onClose()
      }
    }
  }, [lastMessage, onClose])

  // Handle escape key to close presentation
  useEffect(() => {
    const handleKeyPress = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && onClose) {
        onClose()
      }
    }

    document.addEventListener('keydown', handleKeyPress)
    return () => {
      document.removeEventListener('keydown', handleKeyPress)
    }
  }, [onClose])

  // Component mounted - no logging needed (would clutter console)

  // Always render in fullscreen mode for presentation - no UI controls needed
  // Show baseline luminance color when not playing, stimulus frames when playing
  return (
    <div
      className="fixed inset-0 z-50 cursor-none"
      style={{
        width: '100vw',
        height: '100vh',
        overflow: 'hidden',
        backgroundColor: baselineColor
      }}
    >
      <canvas
        ref={canvasRef}
        className="w-full h-full"
        style={{
          maxWidth: '100vw',
          maxHeight: '100vh',
          objectFit: 'contain',
          display: isPlayingStimulus ? 'block' : 'none'
        }}
      />
    </div>
  )
}

export default StimulusPresentationViewport
