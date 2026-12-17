import { taskLabels } from './content'
import type { ProgressEvent } from './types'

export interface ToolCall {
  id: string
  parent?: string
  event: ProgressEvent
}

/** Match each terminal event to its own invocation, including repeated tool calls. */
export function activitySteps(events: ProgressEvent[]) {
  const nodes = new Map<string, ProgressEvent>()
  const tools: ToolCall[] = []
  let activeNode: string | undefined
  for (const event of events) {
    if (event.kind === 'node' && taskLabels[event.actor]) {
      nodes.set(event.actor, event)
      if (event.status === 'running') activeNode = event.actor
    }
    if (event.kind !== 'tool') continue
    const pending = [...tools]
      .reverse()
      .find(
        (call) =>
          call.event.run_id === event.run_id &&
          call.event.actor === event.actor &&
          call.event.status === 'running',
      )
    if (event.status !== 'running' && pending) {
      pending.event = event
    } else {
      tools.push({ id: `${event.run_id}-${event.seq}`, parent: event.parent || activeNode, event })
    }
  }
  return { nodes: [...nodes.values()], tools }
}

export function toolLabel(call: ToolCall) {
  const { actor } = call.event
  const simulated = actor.startsWith('mock.')
  const provider = simulated
    ? 'MCP mô phỏng'
    : actor.startsWith('serpapi.')
      ? 'SerpApi MCP'
      : actor.startsWith('booking.')
        ? 'Booking MCP'
        : 'MCP'
  if (call.event.engine === 'google_travel_explore')
    return { provider, action: 'Tra giá tham khảo trên Google Travel Explore' }
  if (call.event.deep_search) return { provider, action: 'Tìm sâu chuyến bay trên Google Flights' }
  const action =
    call.event.engine === 'google_hotels'
      ? 'Tìm khách sạn trên Google Hotels'
      : actor.includes('booking_options')
        ? 'Tra nơi bán vé'
        : actor.includes('hotel_by_name')
          ? 'Tra chi tiết khách sạn'
          : actor.includes('hotel') || call.parent === 'hotel_agent'
            ? 'Tìm khách sạn'
            : actor.includes('places') || call.parent === 'place_agent'
              ? simulated
                ? 'Tìm địa điểm'
                : 'Tìm địa điểm trên Google Maps'
              : actor.includes('flight') || call.parent === 'flight_agent'
                ? 'Tìm chuyến bay'
                : 'Tra cứu dữ liệu'
  return { provider, action }
}
