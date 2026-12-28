/** Error envelope returned by every Pakka API error. */
export interface ApiErrorBody {
  code: string
  message: string
  request_id: string | null
  retryable: boolean
}
