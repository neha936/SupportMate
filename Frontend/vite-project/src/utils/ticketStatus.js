/**
 * Single source of truth for ticket status bucketing — mirrors the backend
 * TicketService._status_bucket logic so dashboard cards, filtered lists, and
 * charts always agree.
 *
 * resolved -> status 'resolved'
 * pending  -> status 'pending', awaiting customer response, or held AI review
 * open     -> everything else
 */
export function derivedTicketStatus(ticket) {
  if (!ticket) return 'open'
  if (ticket.status === 'resolved') return 'resolved'
  if (
    ticket.status === 'pending' ||
    ticket.awaiting_response ||
    ticket.pending_review
  ) {
    return 'pending'
  }
  return 'open'
}
