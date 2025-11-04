/// <reference path="../types/electron.d.ts" />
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
  channels: number
  frame_data: ArrayBuffer | Buffer
}

/**
 * WebGL renderer for high-performance grayscale frame display
 *
 * Advantages over Canvas 2D:
 * - Native grayscale texture support (no conversion needed)
 * - GPU-accelerated rendering
 * - Zero JavaScript conversion overhead
 * - 10-100x faster for large frames
 *
 * Uses single-channel (GL_LUMINANCE/GL_RED) textures directly
 */
export function useWebGLFrameRenderer() {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const glRef = useRef<WebGLRenderingContext | null>(null)
  const programRef = useRef<WebGLProgram | null>(null)
  const textureRef = useRef<WebGLTexture | null>(null)
  const frameCache = useRef<Map<number, Uint8Array>>(new Map())

  // Initialize WebGL context and shader program
  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) {
      hookLogger.warn('Canvas ref not available for WebGL initialization')
      return
    }

    try {
      // Get WebGL context (try WebGL2 first, fallback to WebGL1)
      const gl = canvas.getContext('webgl2', {
        alpha: false,
        antialias: false,
        preserveDrawingBuffer: false,
        powerPreference: 'high-performance'
      }) as WebGLRenderingContext | null || canvas.getContext('webgl', {
        alpha: false,
        antialias: false,
        preserveDrawingBuffer: false,
        powerPreference: 'high-performance'
      })

      if (!gl) {
        hookLogger.error('WebGL not supported by this browser/system')
        return
      }

      glRef.current = gl
      hookLogger.info('WebGL context created successfully')

      // Vertex shader - simple fullscreen quad
      const vertexShaderSource = `
        attribute vec2 a_position;
        attribute vec2 a_texCoord;
        varying vec2 v_texCoord;

        void main() {
          gl_Position = vec4(a_position, 0.0, 1.0);
          v_texCoord = a_texCoord;
        }
      `

      // Fragment shader - display grayscale texture
      const fragmentShaderSource = `
        precision mediump float;
        uniform sampler2D u_texture;
        varying vec2 v_texCoord;

        void main() {
          // Sample single-channel grayscale texture
          float gray = texture2D(u_texture, v_texCoord).r;
          // Output as RGB (all channels same value)
          gl_FragColor = vec4(gray, gray, gray, 1.0);
        }
      `

      // Compile shaders
      const vertexShader = gl.createShader(gl.VERTEX_SHADER)!
      gl.shaderSource(vertexShader, vertexShaderSource)
      gl.compileShader(vertexShader)

      if (!gl.getShaderParameter(vertexShader, gl.COMPILE_STATUS)) {
        hookLogger.error('Vertex shader compile error:', gl.getShaderInfoLog(vertexShader))
        return
      }

      const fragmentShader = gl.createShader(gl.FRAGMENT_SHADER)!
      gl.shaderSource(fragmentShader, fragmentShaderSource)
      gl.compileShader(fragmentShader)

      if (!gl.getShaderParameter(fragmentShader, gl.COMPILE_STATUS)) {
        hookLogger.error('Fragment shader compile error:', gl.getShaderInfoLog(fragmentShader))
        return
      }

      // Link program
      const program = gl.createProgram()!
      gl.attachShader(program, vertexShader)
      gl.attachShader(program, fragmentShader)
      gl.linkProgram(program)

      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
        hookLogger.error('Program link error:', gl.getProgramInfoLog(program))
        return
      }

      programRef.current = program
      gl.useProgram(program)

      // Set up fullscreen quad geometry
      const positions = new Float32Array([
        -1, -1,  // bottom-left
         1, -1,  // bottom-right
        -1,  1,  // top-left
         1,  1,  // top-right
      ])

      const texCoords = new Float32Array([
        0, 1,  // bottom-left
        1, 1,  // bottom-right
        0, 0,  // top-left
        1, 0,  // top-right
      ])

      // Position buffer
      const positionBuffer = gl.createBuffer()
      gl.bindBuffer(gl.ARRAY_BUFFER, positionBuffer)
      gl.bufferData(gl.ARRAY_BUFFER, positions, gl.STATIC_DRAW)

      const positionLocation = gl.getAttribLocation(program, 'a_position')
      gl.enableVertexAttribArray(positionLocation)
      gl.vertexAttribPointer(positionLocation, 2, gl.FLOAT, false, 0, 0)

      // Texture coordinate buffer
      const texCoordBuffer = gl.createBuffer()
      gl.bindBuffer(gl.ARRAY_BUFFER, texCoordBuffer)
      gl.bufferData(gl.ARRAY_BUFFER, texCoords, gl.STATIC_DRAW)

      const texCoordLocation = gl.getAttribLocation(program, 'a_texCoord')
      gl.enableVertexAttribArray(texCoordLocation)
      gl.vertexAttribPointer(texCoordLocation, 2, gl.FLOAT, false, 0, 0)

      // Create texture
      const texture = gl.createTexture()!
      textureRef.current = texture
      gl.bindTexture(gl.TEXTURE_2D, texture)

      // Set texture parameters for nearest-neighbor (no interpolation)
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST)
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST)

      hookLogger.info('WebGL renderer initialized successfully')

    } catch (error) {
      hookLogger.error('WebGL initialization error:', error)
    }

    // Cleanup
    return () => {
      if (glRef.current && textureRef.current) {
        glRef.current.deleteTexture(textureRef.current)
      }
      if (glRef.current && programRef.current) {
        glRef.current.deleteProgram(programRef.current)
      }
    }
  }, [])

  const renderFrame = useCallback((frameData: FrameData) => {
    const canvas = canvasRef.current
    const gl = glRef.current
    const texture = textureRef.current
    const program = programRef.current

    if (!canvas) {
      hookLogger.warn('[useWebGLFrameRenderer] Canvas not available')
      return
    }

    if (!gl || !texture || !program) {
      // WebGL initialization not complete yet - this is expected during startup
      // Only log once to avoid spam
      if (!glRef.current) {
        hookLogger.debug('[useWebGLFrameRenderer] WebGL initialization pending, skipping frame')
      }
      return
    }

    const { width_px, height_px, frame_data, frame_id, channels = 1 } = frameData

    // Validate we have required fields
    if (!width_px || !height_px || !frame_data) {
      hookLogger.warn('[useWebGLFrameRenderer] Missing required frame data fields')
      return
    }

    // Only support single-channel grayscale (default to 1 if not specified)
    if (channels !== 1) {
      hookLogger.error(`WebGL renderer only supports grayscale (1 channel), got ${channels} channels`)
      return
    }

    // Resize canvas if needed
    if (canvas.width !== width_px || canvas.height !== height_px) {
      canvas.width = width_px
      canvas.height = height_px
      gl.viewport(0, 0, width_px, height_px)
      frameCache.current.clear()
    }

    // Check cache first
    let uint8Array = frameCache.current.get(frame_id)

    if (!uint8Array) {
      // Convert frame data to Uint8Array
      if (frame_data instanceof Uint8Array) {
        uint8Array = frame_data
      } else if (frame_data instanceof ArrayBuffer) {
        uint8Array = new Uint8Array(frame_data)
      } else if (ArrayBuffer.isView(frame_data)) {
        // Type assertion needed because TypeScript's type narrowing doesn't handle this well
        const typedArray = frame_data as ArrayBufferView
        uint8Array = new Uint8Array(
          typedArray.buffer,
          typedArray.byteOffset || 0,
          typedArray.byteLength
        )
      } else {
        hookLogger.error('Unsupported frame data type')
        return
      }

      // Cache the grayscale data (limit cache size)
      if (frameCache.current.size > 100) {
        const firstKey = frameCache.current.keys().next().value
        frameCache.current.delete(firstKey)
      }
      frameCache.current.set(frame_id, uint8Array)
    }

    // Upload grayscale data directly to GPU as single-channel texture
    // GL_LUMINANCE treats single channel as grayscale (R=G=B=value, A=1)
    gl.bindTexture(gl.TEXTURE_2D, texture)
    gl.texImage2D(
      gl.TEXTURE_2D,
      0,                    // mipmap level
      gl.LUMINANCE,         // internal format (single channel)
      width_px,
      height_px,
      0,                    // border
      gl.LUMINANCE,         // format (single channel)
      gl.UNSIGNED_BYTE,     // data type
      uint8Array            // raw grayscale data - NO CONVERSION!
    )

    // Render fullscreen quad with texture
    // Uses requestAnimationFrame for VSync synchronization
    requestAnimationFrame(() => {
      if (!gl || !program) {
        hookLogger.debug('WebGL context or program not available during render')
        return
      }

      const displayTimestampUs = Math.round(performance.now() * 1000)

      gl.clear(gl.COLOR_BUFFER_BIT)
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)

      // Send display timestamp for correlation
      // Type cast as Record<string, unknown> since this is a generic IPC message
      window.electronAPI?.sendToPython({
        type: 'display_timestamp',
        frame_id: frame_id,
        display_timestamp_us: displayTimestampUs
      } as Record<string, unknown> as any).catch(err => hookLogger.error('Failed to send display timestamp:', err))
    })

  }, [])

  return { canvasRef, renderFrame }
}
