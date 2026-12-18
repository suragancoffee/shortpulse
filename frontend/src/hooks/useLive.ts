import { createContext, useContext } from 'react'
import type { ClickEvent } from '../lib/types'
import type { LiveStatus } from './useLiveAnalytics'

export interface LiveContextValue {
  status: LiveStatus
  /** Increments on every live click: pages add it to their query deps to refetch silently. */
  version: number
  lastEvent: ClickEvent | null
}

export const LiveContext = createContext<LiveContextValue>({ status: 'offline', version: 0, lastEvent: null })

export const useLive = () => useContext(LiveContext)
