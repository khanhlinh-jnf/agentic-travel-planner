import { expect, test } from '@playwright/test'
import { activitySteps, toolLabel } from '../src/lib/activity'
import type { ProgressEvent } from '../src/lib/types'

const event = (
  seq: number,
  actor: string,
  status: string,
  kind = 'tool',
  parent?: string,
): ProgressEvent => ({
  run_id: 'test-run',
  seq,
  actor,
  status,
  kind,
  parent,
  detail: '',
  elapsed_ms: seq * 100,
})

test('MCP invocations retain their agent, repeated calls, elapsed time, and errors', () => {
  const steps = activitySteps([
    event(1, 'flight_agent', 'running', 'node'),
    event(2, 'serpapi.search', 'running', 'tool', 'flight_agent'),
    { ...event(3, 'serpapi.search', 'success'), duration_ms: 1400 },
    event(4, 'serpapi.search', 'running', 'tool', 'flight_agent'),
    { ...event(5, 'serpapi.search', 'error'), duration_ms: 500 },
    event(6, 'flight_agent', 'fallback', 'node'),
    event(7, 'mock.search_flights_mock', 'running', 'tool', 'flight_agent'),
    event(8, 'mock.search_flights_mock', 'success'),
  ])
  expect(steps.nodes).toHaveLength(1)
  expect(steps.nodes[0].status).toBe('fallback')
  expect(steps.tools.map((call) => call.event.status)).toEqual(['success', 'error', 'success'])
  expect(steps.tools.map((call) => call.parent)).toEqual([
    'flight_agent',
    'flight_agent',
    'flight_agent',
  ])
  expect(steps.tools[0].event.duration_ms).toBe(1400)
  expect(toolLabel(steps.tools[0])).toEqual({ provider: 'SerpApi MCP', action: 'Tìm chuyến bay' })
  expect(toolLabel(steps.tools[2]).provider).toBe('MCP mô phỏng')
})

test('standalone and in-flight MCP events stay visible without fabricating completion', () => {
  const steps = activitySteps([
    event(1, 'booking.find_hotel_by_name', 'error'),
    event(2, 'place_agent', 'running', 'node'),
    event(3, 'serpapi.search', 'running'),
  ])
  expect(steps.tools).toHaveLength(2)
  expect(steps.tools[0].parent).toBeUndefined()
  expect(steps.tools[1].event.status).toBe('running')
  expect(toolLabel(steps.tools[1]).action).toBe('Tìm địa điểm trên Google Maps')
})

test('Google Hotels calls use the hotel label even outside the planning node', () => {
  const steps = activitySteps([
    { ...event(1, 'serpapi.search', 'running'), engine: 'google_hotels' },
    { ...event(2, 'serpapi.search', 'success'), engine: 'google_hotels' },
  ])
  expect(toolLabel(steps.tools[0])).toEqual({
    provider: 'SerpApi MCP',
    action: 'Tìm khách sạn trên Google Hotels',
  })
})
