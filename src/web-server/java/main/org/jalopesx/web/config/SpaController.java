package org.jalopesx.web.config;

import org.springframework.stereotype.Controller;
import org.springframework.web.bind.annotation.GetMapping;

/** Routes of the React front end: the browser may open (or reload) any of them, and they all load the same page. */
@Controller
public class SpaController {

    @GetMapping({"/", "/chat", "/chat/{id}", "/knowledge", "/knowledge/{id}", "/admin", "/admin/{page}", "/admin/{page}/{id}"})
    public String index() {
        return "forward:/index.html";
    }
}
