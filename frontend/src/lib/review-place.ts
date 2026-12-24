import { createContext, useContext } from "react";

import { NO_FILTER, type FilterValues, type Group } from "@/lib/review-filter";

/** Where the user is in the review. Kept only in memory, while the page is open. */
export interface ReviewPlace {
  group: Group;
  filter: FilterValues;
  offset: number;
  /** The row that the user worked with last, or null. */
  rowId: string | null;
}

const START: ReviewPlace = {
  group: "needs_review",
  filter: NO_FILTER,
  offset: 0,
  rowId: null,
};

export interface PlaceKeeper {
  load: () => ReviewPlace;
  /** Null: start anew, for example because no file is open any more. */
  save: (place: ReviewPlace | null) => void;
}

export function createPlaceKeeper(): PlaceKeeper {
  let kept = START;
  return {
    load: () => kept,
    save: (place) => {
      kept = place ?? START;
    },
  };
}

/** Outlives the review page, so that a visit to another page does not lose the place. */
export const PlaceKeeperContext = createContext(createPlaceKeeper());

export function usePlaceKeeper(): PlaceKeeper {
  return useContext(PlaceKeeperContext);
}
