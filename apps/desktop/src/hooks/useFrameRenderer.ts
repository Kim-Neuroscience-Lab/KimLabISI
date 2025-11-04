import { useRef, useEffect, useCallback } from 'react'
import { hookLogger } from '../utils/logger'

interface FrameData {
  frame_id: number
  timestamp_us: number
  frame_index: number
  direction: string
  angle_degrees: number
  width_px: number
  height_px: number
  frame_data: ArrayBuffer | Buffer
}

/**
 * DEPRECATED: Canvas 2D frame renderer
 * 
 * This hook has been deprecated in favor of useWebGLFrameRenderer for improved performance.
 * 
 * Reasons for deprecation:
 * - WebGL is 10-100x faster for grayscale rendering (GPU-accelerated)
 * - No JavaScript-side grayscale→RGBA conversion needed
 * - Native GPU support for single-channel textures
 * - Better VSync synchronization and timing precision
 * 
 * Migration Guide:
 * Replace:
 *   import { useFrameRenderer } from '@/hooks/useFrameRenderer'
 * With:
 *   import { useWebGLFrameRenderer as useFrameRenderer } from '@/hooks/useWebGLFrameRenderer'
 * 
 * Both hooks have identical return signatures and handle grayscale frames identically.
 * No other code changes needed.
 * 
 * @deprecated Use useWebGLFrameRenderer instead
 */
export function useFrameRenderer() {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const frameCache = useRef<Map<number, ImageData>>(new Map())

  hookLogger.warn('[useFrameRenderer] DEPRECATED: Use useWebGLFrameRenderer instead for better performance')

  const renderFrame = useCallback((frameData: FrameData) => {
    const canvas = canvasRef.current
    if (!canvas) {
      console.warn('[useFrameRenderer] Canvas ref not available!')
      return
    }

    const { width_px, height_px, frame_data, frame_id } = frameData

    // Set canvas dimensions if they've changed
    if (canvas.width !== width_px || canvas.height !== height_px) {
      canvas.width = width_px
      canvas.height = height_px
      frameCache.current.clear() // Clear cache on dimension change
    }

    const ctx = canvas.getContext('2d', { willReadFrequently: false })
    if (!ctx) return

    // Check cache first
    const cached = frameCache.current.get(frame_id)
    if (cached) {
      // Use requestAnimationFrame to capture exact vsync timestamp
      requestAnimationFrame(() => {
        const displayTimestampUs = Math.round(performance.now() * 1000) // Convert ms to microseconds
        ctx.putImageData(cached, 0, 0)

        // Send display timestamp to main process for correlation
        window.electronAPI?.sendToPython({
          type: 'display_timestamp',
          frame_id: frame_id,
          display_timestamp_us: displayTimestampUs
        }).catch(err => hookLogger.error('Failed to send display timestamp:', err))
      })
      return
    }

    // Convert frame data to Uint8Array
    let uint8Array: Uint8Array

    if (frame_data instanceof Uint8Array) {
      uint8Array = frame_data
    } else if (frame_data instanceof ArrayBuffer) {
      uint8Array = new Uint8Array(frame_data)
    } else if (ArrayBuffer.isView(frame_data)) {
      uint8Array = new Uint8Array(
        frame_data.buffer,
        frame_data.byteOffset || 0,
        frame_data.byteLength
      )
    } else if (Array.isArray(frame_data)) {
      uint8Array = Uint8Array.from(frame_data)
    } else {
      hookLogger.error('Unsupported frame data type:', frame_data?.constructor?.name)
      return
    }

    const totalPixels = width_px * height_px
    const channels = uint8Array.length / totalPixels

    // Create ImageData for canvas rendering
    const imageData = ctx.createImageData(width_px, height_px)

    if (channels === 4) {
      // RGBA format - direct transfer (legacy support)
      imageData.data.set(uint8Array)
    } else if (channels === 1) {
      // Grayscale format - convert to RGBA for Canvas API
      // OPTIMIZED: Process in batches to minimize loop overhead
      const rgbaData = imageData.data
      let srcIdx = 0
      let dstIdx = 0

      // Process 4 pixels at a time to reduce loop iterations by 4x
      const batch = totalPixels >> 2 // Divide by 4
      const remainder = totalPixels & 3 // Modulo 4

      for (let b = 0; b < batch; b++) {
        // Pixel 1
        const g1 = uint8Array[srcIdx++]
        rgbaData[dstIdx++] = g1
        rgbaData[dstIdx++] = g1
        rgbaData[dstIdx++] = g1
        rgbaData[dstIdx++] = 255

        // Pixel 2
        const g2 = uint8Array[srcIdx++]
        rgbaData[dstIdx++] = g2
        rgbaData[dstIdx++] = g2
        rgbaData[dstIdx++] = g2
        rgbaData[dstIdx++] = 255

        // Pixel 3
        const g3 = uint8Array[srcIdx++]
        rgbaData[dstIdx++] = g3
        rgbaData[dstIdx++] = g3
        rgbaData[dstIdx++] = g3
        rgbaData[dstIdx++] = 255

        // Pixel 4
        const g4 = uint8Array[srcIdx++]
        rgbaData[dstIdx++] = g4
        rgbaData[dstIdx++] = g4
        rgbaData[dstIdx++] = g4
        rgbaData[dstIdx++] = 255
      }

      // Handle remaining pixels
      for (let r = 0; r < remainder; r++) {
        const gray = uint8Array[srcIdx++]
        rgbaData[dstIdx++] = gray
        rgbaData[dstIdx++] = gray
        rgbaData[dstIdx++] = gray
        rgbaData[dstIdx++] = 255
      }
    } else {
      hookLogger.error(`Unexpected channel count: ${channels}. Expected 1 (grayscale) or 4 (RGBA).`)
      return
    }

    // Cache the converted image (limit cache size)
    if (frameCache.current.size > 100) {
      const firstKey = frameCache.current.keys().next().value
      frameCache.current.delete(firstKey)
    }
    frameCache.current.set(frame_id, imageData)

    // Use requestAnimationFrame to capture exact vsync timestamp when frame is displayed
    requestAnimationFrame(() => {
      const displayTimestampUs = Math.round(performance.now() * 1000) // Convert ms to microseconds
      ctx.putImageData(imageData, 0, 0)

      // Send display timestamp to main process for correlation
      window.electronAPI?.sendToPython({
        type: 'display_timestamp',
        frame_id: frame_id,
        display_timestamp_us: displayTimestampUs
      }).catch(err => hookLogger.error('Failed to send display timestamp:', err))
    })
  }, [])

  return { canvasRef, renderFrame }
}
