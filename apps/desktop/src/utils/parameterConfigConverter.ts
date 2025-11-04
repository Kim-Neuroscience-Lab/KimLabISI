/**
 * Utility to convert backend parameter_config to frontend ParameterConfig format
 *
 * This ensures the backend is the Single Source of Truth (SSoT) for parameter definitions.
 * Frontend no longer needs hardcoded parameter lists - all UI is built dynamically from backend config.
 */

import { ParameterConfig } from '../components/ParameterSection'

/**
 * Convert a snake_case parameter key to a human-readable label
 * Examples:
 *   exposure_ms -> Exposure
 *   camera_fps -> Camera FPS
 *   monitor_distance_cm -> Monitor Distance
 */
function keyToLabel(key: string): string {
  // Special cases for acronyms/abbreviations
  const specialCases: Record<string, string> = {
    'fps': 'FPS',
    'px': 'Pixels',
    'cm': '',
    'ms': '',
    'deg': '',
    'mm2': '',
    'sd': 'SD',
    'vfs': 'VFS',
    'id': 'ID'
  }

  // Remove unit suffixes (they're in the unit field)
  const withoutUnit = key.replace(/_(ms|px|cm|deg|mm2|sd|hz|sec)$/i, '')

  // Split by underscore and capitalize each word
  const words = withoutUnit.split('_').map(word => {
    const lower = word.toLowerCase()
    if (specialCases[lower] !== undefined) {
      return specialCases[lower]
    }
    return word.charAt(0).toUpperCase() + word.slice(1)
  })

  return words.filter(w => w).join(' ')
}

/**
 * Convert backend parameter definition to frontend ParameterConfig
 */
function convertParameterDef(
  key: string,
  backendDef: Record<string, any>,
  options?: Array<{ value: string; label: string }>
): ParameterConfig {
  const config: ParameterConfig = {
    key,
    label: keyToLabel(key),
    type: backendDef.type || 'text'
  }

  // Add optional fields if present
  if (backendDef.min !== undefined) config.min = backendDef.min
  if (backendDef.max !== undefined) config.max = backendDef.max
  if (backendDef.step !== undefined) config.step = backendDef.step
  if (backendDef.unit) config.unit = backendDef.unit
  if (backendDef.placeholder) config.placeholder = backendDef.placeholder

  // Handle select type with options
  if (backendDef.type === 'select' && options) {
    config.options = options
  }

  return config
}

/**
 * Build ParameterConfig array for a parameter group from backend config
 *
 * @param groupName - Parameter group name (e.g., 'camera', 'monitor')
 * @param backendConfig - Backend parameter_config object
 * @param currentParams - Current parameter values (for dynamic options)
 * @param disabledKeys - Keys that should be disabled (e.g., auto-detected hardware params)
 * @returns Array of ParameterConfig for the group
 */
export function buildParameterConfigs(
  groupName: string,
  backendConfig: Record<string, any>,
  currentParams: Record<string, any> = {},
  disabledKeys: string[] = []
): ParameterConfig[] {
  // Return empty array if backend config not yet loaded (initial render)
  if (!backendConfig || Object.keys(backendConfig).length === 0) {
    return []
  }

  const groupConfig = backendConfig[groupName]
  if (!groupConfig) {
    console.warn(`[ParameterConfigConverter] No config found for group: ${groupName}`)
    return []
  }

  const configs: ParameterConfig[] = []

  // Define display order for each group (parameters will appear in this order)
  const displayOrder: Record<string, string[]> = {
    camera: ['selected_camera', 'exposure_ms', 'camera_fps', 'camera_width_px', 'camera_height_px'],
    monitor: ['selected_display', 'monitor_distance_cm', 'monitor_lateral_angle_deg',
              'monitor_tilt_angle_deg', 'monitor_width_cm', 'monitor_height_cm',
              'monitor_width_px', 'monitor_height_px', 'monitor_fps'],
    session: ['session_name', 'animal_id', 'animal_age'],
    stimulus: ['checker_size_deg', 'bar_width_deg', 'drift_speed_deg_per_sec',
               'strobe_rate_hz', 'contrast', 'background_luminance'],
    acquisition: ['baseline_sec', 'between_sec', 'cycles', 'directions'],
    analysis: ['area_min_size_mm2', 'coherence_threshold', 'gradient_window_size',
               'magnitude_threshold', 'phase_filter_sigma', 'response_threshold_percent',
               'ring_size_mm', 'smoothing_sigma', 'vfs_threshold_sd']
  }

  const order = displayOrder[groupName] || Object.keys(groupConfig)

  for (const key of order) {
    const paramDef = groupConfig[key]
    if (!paramDef) continue

    let options: Array<{ value: string; label: string }> | undefined

    // Handle dynamic options (e.g., available_cameras, available_displays)
    if (paramDef.options_from) {
      const optionsSource = currentParams[paramDef.options_from]
      if (Array.isArray(optionsSource)) {
        options = optionsSource.map((opt: string) => ({ value: opt, label: opt }))
      }
    }

    const config = convertParameterDef(key, paramDef, options)

    // Mark as disabled if in disabledKeys
    if (disabledKeys.includes(key)) {
      config.disabled = true
    }

    configs.push(config)
  }

  return configs
}

/**
 * Get all parameter groups and their configs from backend config
 */
export function getAllParameterConfigs(
  backendConfig: Record<string, any>,
  allParams: Record<string, any> = {}
): Record<string, ParameterConfig[]> {
  const groups = ['session', 'camera', 'monitor', 'stimulus', 'acquisition', 'analysis']
  const result: Record<string, ParameterConfig[]> = {}

  for (const group of groups) {
    result[group] = buildParameterConfigs(
      group,
      backendConfig,
      allParams[group] || {}
    )
  }

  return result
}
