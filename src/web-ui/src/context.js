import { createContext, useContext } from "react";

/** User, settings and layout state shared by the pages. */
export const AppContext = createContext(null);

export function useApp() {
    return useContext(AppContext);
}
