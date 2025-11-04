import React, { useState } from 'react'
import { componentLogger } from '../utils/logger'
import { buildParameterConfigs } from '../utils/parameterConfigConverter'
import {
  SlidersHorizontal,
  FolderCog,
  MonitorCog,
  Columns3Cog,
  Video,
  FileVideoCamera,
  BrainCog,
  LucideIcon
} from 'lucide-react'
import { ParameterSection, ParameterConfig } from './ParameterSection'
import { useParameters } from '../hooks/useParameters'
import type { ISIMessage } from '../types/ipc-messages'
import type {
  SystemStatus,
  SystemStatusValue,
  CameraInfo,
  DisplayInfo,
  SessionParameters,
  MonitorParameters,
  StimulusParameters,
  AcquisitionParameters,
  AnalysisParameters,
  CameraParameters
} from '../types/shared'

/**
 * ARCHITECTURAL CHANGE: Backend parameter_config is now the Single Source of Truth (SSoT)
 *
 * Previously, the frontend had hardcoded parameter lists that had to be manually updated
 * whenever parameters were added/changed in the backend. This created maintenance burden
 * and architectural inconsistency.
 *
 * Now, all parameter configurations are dynamically built from the backend's parameter_config,
 * which is sent via parameters_snapshot. The buildParameterConfigs utility converts the
 * backend format to frontend ParameterConfig format.
 *
 * Benefits:
 * - Backend is the SSoT (no duplication)
 * - Adding new parameters to backend automatically updates UI
 * - No manual frontend changes needed for parameter definitions
 * - Consistent validation, types, ranges across backend and frontend
 */

interface ControlPanelProps {
  isConnected: boolean
  isExperimentRunning: boolean
  systemStatus: SystemStatus
  onStopExperiment: () => void
  parameterState: ReturnType<typeof useParameters>
  sendCommand?: (command: ISIMessage) => Promise<{ success: boolean; error?: string }>
  onCollapseChange?: (isCollapsed: boolean) => void
  isReady: boolean
}

interface CollapsibleSectionProps {
  title: string
  icon: LucideIcon
  sectionKey: string
  isCollapsed: boolean
  onToggle: (sectionKey: string) => void
  children: React.ReactNode
}

const CollapsibleSection: React.FC<CollapsibleSectionProps> = ({
  title,
  icon: Icon,
  sectionKey,
  isCollapsed,
  onToggle,
  children
}) => (
  <div className="border-b border-sci-secondary-700">
    <div className={`h-12 flex items-center gap-2 px-4 ${!isCollapsed ? 'border-b border-sci-secondary-700' : ''}`}>
      <Icon
        className="w-4 h-4 cursor-pointer hover:text-sci-primary-400 transition-colors"
        onClick={() => onToggle(sectionKey)}
      />
      <h3 className="text-sm font-semibold text-sci-secondary-200">{title}</h3>
    </div>
    {!isCollapsed && (
      <div className="px-4 pt-4 pb-8 space-y-4">
        {children}
      </div>
    )}
  </div>
)

const ControlPanel: React.FC<ControlPanelProps> = ({
  isConnected,
  systemStatus,
  onCollapseChange,
  isReady,
  parameterState,
  sendCommand
}) => {
  const {
    sessionParams,
    monitorParams,
    stimulusParams,
    cameraParams,
    acquisitionParams,
    analysisParams,
    availableCameras,
    availableDisplays,
    parameterConfig,
    updateParameters
  } = parameterState

  // Debug logging
  React.useEffect(() => {
    componentLogger.debug('[ControlPanel] Parameter state updated:', {
      sessionParams,
      monitorParams,
      stimulusParams,
      cameraParams,
      acquisitionParams,
      analysisParams,
      availableCameras,
      availableDisplays
    })
  }, [sessionParams, monitorParams, stimulusParams, cameraParams, acquisitionParams, analysisParams, availableCameras, availableDisplays])

  const handleParameterChange = React.useCallback(async (section: string, params: Record<string, any>) => {
    try {
      await updateParameters(section as any, params)
      componentLogger.debug(`Updated ${section} parameters:`, params)
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : String(error)
      componentLogger.error(`Failed to update ${section} parameters:`, { errorMessage, params })
    }
  }, [updateParameters])

  // REMOVED: Autonomous camera/monitor selection
  // Backend is the SSoT and auto-selects hardware on startup based on detection logic.
  // Frontend only sends user-initiated parameter changes through handleParameterChange(),
  // which flows through backend and returns via parameters_snapshot.
  // This ensures backend hardware preference logic (e.g., non-FaceTime cameras) is respected.

  React.useEffect(() => {
    if (!cameraParams?.selected_camera || !sendCommand || !isReady) {
      return
    }

    sendCommand({
      type: 'get_camera_capabilities',
      camera_name: cameraParams.selected_camera
    }).catch(error => {
      componentLogger.error('Failed to send camera capabilities request:', error)
    })
  }, [cameraParams?.selected_camera, sendCommand, isReady, handleParameterChange])

  React.useEffect(() => {
    if (!monitorParams?.selected_display || !sendCommand || !isReady) {
      return
    }

    sendCommand({
      type: 'get_display_capabilities',
      display_id: monitorParams.selected_display
    }).catch(error => {
      componentLogger.error('Failed to send display capabilities request:', error)
    })
  }, [monitorParams?.selected_display, sendCommand, isReady, handleParameterChange])

  // Collapse state management
  const [isControlPanelCollapsed, setIsControlPanelCollapsed] = useState(true)
  const [collapsedSections, setCollapsedSections] = useState<{[key: string]: boolean}>({
    session: false,
    monitor: true,
    stimulus: true,
    camera: true,
    acquisition: true,
    analysis: true
  })

  const toggleControlPanel = () => {
    const newCollapsedState = !isControlPanelCollapsed
    setIsControlPanelCollapsed(newCollapsedState)
    onCollapseChange?.(newCollapsedState)
  }

  const toggleSection = (section: string) => {
    setCollapsedSections(prev => {
      const newCollapsedSections = {
        ...prev,
        [section]: !prev[section]
      }

      return newCollapsedSections
    })
  }

  // Auto-collapse control panel if all sections are closed
  React.useEffect(() => {
    const allSectionsClosed = Object.values(collapsedSections).every(isCollapsed => isCollapsed)

    if (allSectionsClosed && !isControlPanelCollapsed) {
      setIsControlPanelCollapsed(true)
      onCollapseChange?.(true)
    }
  }, [collapsedSections, isControlPanelCollapsed, onCollapseChange])

  const handleSectionExpand = (sectionKey: string) => {
    if (isControlPanelCollapsed) {
      setIsControlPanelCollapsed(false)
      onCollapseChange?.(false)
    }
    setCollapsedSections(prev => ({
      ...prev,
      [sectionKey]: false
    }))
  }

  // Ensure control panel is properly collapsed when all sections are collapsed
  // Disabled this auto-collapse behavior to prevent issues with expanding the panel
  // React.useEffect(() => {
  //   const allSectionsClosed = Object.values(collapsedSections).every(isCollapsed => isCollapsed)
  //   if (allSectionsClosed && !isControlPanelCollapsed) {
  //     setIsControlPanelCollapsed(true)
  //     onCollapseChange?.(true)
  //   }
  // }, [collapsedSections, isControlPanelCollapsed, onCollapseChange])


  // Build section configs dynamically from backend parameter_config (SSoT)
  const sectionConfigs = React.useMemo(() => {
    // Hardware parameters that are auto-detected should be disabled
    const hardwareDisabledKeys = ['camera_fps', 'camera_width_px', 'camera_height_px',
                                   'monitor_width_px', 'monitor_height_px', 'monitor_fps']

    return [
      {
        key: 'session',
        title: 'Session',
        icon: FolderCog,
        configs: buildParameterConfigs('session', parameterConfig, sessionParams),
        initialValues: sessionParams ?? {},
        onParametersChange: (params: Record<string, any>) => handleParameterChange('session', params)
      },
      {
        key: 'camera',
        title: 'Camera',
        icon: Video,
        configs: buildParameterConfigs('camera', parameterConfig, cameraParams, hardwareDisabledKeys),
        initialValues: cameraParams ?? {},
        onParametersChange: (params: Record<string, any>) => handleParameterChange('camera', params)
      },
      {
        key: 'monitor',
        title: 'Monitor',
        icon: MonitorCog,
        configs: buildParameterConfigs('monitor', parameterConfig, monitorParams, hardwareDisabledKeys),
        initialValues: monitorParams ?? {},
        onParametersChange: (params: Record<string, any>) => handleParameterChange('monitor', params)
      },
      {
        key: 'stimulus',
        title: 'Stimulus',
        icon: Columns3Cog,
        configs: buildParameterConfigs('stimulus', parameterConfig, stimulusParams),
        initialValues: stimulusParams ?? {},
        onParametersChange: (params: Record<string, any>) => handleParameterChange('stimulus', params)
      },
      {
        key: 'acquisition',
        title: 'Acquisition',
        icon: FileVideoCamera,
        configs: buildParameterConfigs('acquisition', parameterConfig, acquisitionParams),
        initialValues: acquisitionParams ?? {},
        onParametersChange: (params: Record<string, any>) => handleParameterChange('acquisition', params)
      },
      {
        key: 'analysis',
        title: 'Analysis',
        icon: BrainCog,
        configs: buildParameterConfigs('analysis', parameterConfig, analysisParams),
        initialValues: analysisParams ?? {},
        onParametersChange: (params: Record<string, any>) => handleParameterChange('analysis', params)
      }
    ]
  }, [
    parameterConfig,
    sessionParams,
    cameraParams,
    monitorParams,
    stimulusParams,
    acquisitionParams,
    analysisParams,
    handleParameterChange
  ])

  if (isControlPanelCollapsed) {
    return (
      <div className="w-12 h-full bg-sci-secondary-800 border-r border-sci-secondary-700 flex flex-col">
        {/* Control Panel Icon - Always in top-left */}
        <div className="h-12 flex items-center justify-center border-b border-sci-secondary-700">
          <SlidersHorizontal
            className="w-6 h-6 cursor-pointer text-sci-secondary-200 hover:text-sci-primary-400 transition-colors"
            onClick={toggleControlPanel}
          />
        </div>
        {/* Subsection Icons */}
        <div className="flex-1">
          {sectionConfigs.map(({ key, icon: Icon }) => (
            <div
              key={key}
              className="h-12 flex items-center justify-center"
            >
              <Icon
                className="w-4 h-4 cursor-pointer text-sci-secondary-400 hover:text-sci-primary-400 transition-colors"
                onClick={() => handleSectionExpand(key)}
              />
            </div>
          ))}
        </div>
      </div>
    )
  }

  return (
    <div className="w-80 h-full bg-sci-secondary-800 flex flex-col">
      {/* Control Panel Header with Icon - Always in top-left */}
      <div className="h-12 flex items-center gap-3 px-4 border-b border-sci-secondary-700">
        <SlidersHorizontal
          className="w-6 h-6 cursor-pointer text-sci-secondary-200 hover:text-sci-primary-400 transition-colors"
          onClick={toggleControlPanel}
        />
        <h2 className="text-lg font-semibold text-sci-secondary-100">Control Panel</h2>
      </div>

      {/* Scrollable Content */}
      <div className="flex-1 overflow-y-auto">
        {/* Parameter Sections */}
        {sectionConfigs.map(({ key, title, icon, configs, initialValues, onParametersChange }) => (
          <CollapsibleSection
            key={key}
            title={title}
            icon={icon}
            sectionKey={key}
            isCollapsed={collapsedSections[key]}
            onToggle={toggleSection}
          >
            <ParameterSection
              title={title}
              initialValues={initialValues}
              configs={configs}
              onParametersChange={onParametersChange}
            />
          </CollapsibleSection>
        ))}

      </div>
    </div>
  )
}

export default ControlPanel