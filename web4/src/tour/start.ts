/** The tour listens for this, so the palette and the account menu can start it without importing it. */
export const TOUR_EVENT = "outbound:tour";
export const startTour = () => window.dispatchEvent(new Event(TOUR_EVENT));
