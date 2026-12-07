import os
import re
import time
from traceback import print_exc

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, StaleElementReferenceException

from pathlib import Path

import traceback
from re import sub
from rich.pretty import pprint


# Path to the Firefox profile configured via `firefox --ProfileManager`

# Cecilias:
# PROFILE_DIR ="/home/cecilia/.cache/mozilla/firefox/e6gy67yk.Blackboard"
# DOWNLOAD_DIR = "/home/cecilia/COMP390-BlackboardWebscraper/downloads"

# Lukes:  
# PROFILE_DIR = "/home/box/.config/mozilla/firefox/h7ydrjn2.Blackboard"
# DOWNLOAD_DIR = "/home/box/Downloads/COMP390/COMP390-BlackboardWebscraper/downloads"

# TODO: Luke will integrate Hunter's code into this program and remove this class. Thank you Hunter!
class DownloadManager:
    def __init__(self):
        
        self.root_dir = Path(DOWNLOAD_DIR).expanduser().resolve()
        
        self.files = {}
        self.refresh()

    # condition when handeling files for page elements and selenium webdriver downloads
    def strip_path(self, path):
        return sub(r"\(\d\)", "", sub(r"\.[\w]{2,4}$", "", str(path)))

    # Enumerates files from the download directory and rebuild the hashtable.
    def refresh(self):

        if not self.root_dir.exists():
            os.makedirs(self.root_dir, exist_ok=True)
            return 

        for file in self.root_dir.rglob("*"):

            if file.is_file():
                self.files[self.strip_path(file.resolve())] = True

        return self.files

    # checks whether a file exists in the files hashtable
    def contains(self, filepath):
        # print(f"\n\n\nDEBUG: \n{str(Path(self.root_dir / filepath).resolve())} \n IN FILES?\n\n\n")
        # pprint(self.strip_path(Path(self.root_dir / filepath).resolve()) in self.files.keys())
        return self.strip_path(Path(self.root_dir / filepath).resolve()) in self.files.keys()

    # adds a new filepath to the hash table
    def add(self, filepath):
        """Add a file path to the hashtable."""

        path = Path(filepath).resolve()

        if path.is_file():
            self.files[self.strip_path(path)] = True

    def remove(self, filepath):
        """Remove a file path from the hashtable."""

        self.files.pop(self.strip_path(Path(filepath).resolve()), None)

    # adds download preferences to the firefox driver's Options
    # this allows it to download files to the root directory
    def append_download_options(self, options):

        options.enable_bidi = True
        
        options.set_preference("browser.download.folderList", 2)
        options.set_preference("browser.download.dir", str(self.root_dir))
        options.set_preference("browser.download.useDownloadDir", True)
        options.set_preference(
            "browser.helperApps.neverAsk.saveToDisk",
            "application/pdf,application/octet-stream"
        )
        options.set_preference("pdfjs.disabled", True)

        

    def make_new_directory(self, driver, directory):
        new_directory = f"{self.root_dir}/{directory}"
        
        print(f"[+] DM - NEWDIR: {new_directory}")
        self.root_dir = Path(new_directory).expanduser().resolve()
        
        os.makedirs(new_directory, exist_ok=True)

        driver.browser.set_download_behavior(
            allowed=True,
            destination_folder=str(self.root_dir)
        )
        
    def set_root(self, driver, directory):
        self.root_dir = Path(directory).expanduser().resolve()
        
        driver.browser.set_download_behavior(
            allowed=True,
            destination_folder=str(directory)
        )

        print(f"[+] Setting root to {self.root_dir} now")
        
    def download_file(self, driver, path):
        new_path = f"{self.root_dir}/{path}"
        self.add(new_path)
        
        print(f"[+] DM - DOWNLOADING: {new_path}")
        

    def wait_for_download(self, directory, timeout=60):
        new_directory = f"{self.root_dir}/{directory}"
        print(f"[+] DM - WAITING FOR {new_directory}")
        start = time.time()

        while time.time() - start < timeout:
            
            files = os.listdir("/".join(new_directory.split("/")[:-1]))

            downloading = any(
                f.endswith((".crdownload", ".part", ".tmp"))
                for f in files
            )

            completed = [
                f for f in files
                if not f.endswith((".crdownload", ".part", ".tmp"))
            ]

            if completed and not downloading:
                return completed

            time.sleep(0.5)

        raise TimeoutError("Download did not complete")




# assignment is a content item with either a due date or instructions
# it can write its instructions recorded from browser collection to 
# a file called "instructions.txt" in its directory
class Assignment:   
    def __init__(self, directory, due_date, link):
        self.directory = directory
        self.name = directory.split("/")[-1]
        self.due_date = due_date
        self.link = link
        self.instructions = ""

    def write_to_file(self):
        with open(f"{self.directory}/instructions.txt", "w") as ifile:
            ifile.write(f"""
Assignment Name:    {self.name}
Due Date:           {self.due_date}

Instructions:
{self.instructions}
""")


# Resources is a collection a content links within the same directory
# it can write its titles and links recorded from browser collection to 
# a file called "resources.txt" in its directory
class Resources:
    def __init__(self, path, content):
        self.path = path
        self.content = []

    def write_to_file(self):
        pprint(f"[+] DEBUG R -- Writing {len(self.content)} resources to {self.path}/resources.txt now.")

        with open(f"{self.path}/resources.txt", "w") as rfile:
            content_str = "Resources:\n"
        
            for content in self.content:
                content_str = f"{content_str}\n{content[0]} => {content[1]}"
            
            rfile.write(content_str)


# Browser class handles the ... TODO
class Browser:
    """
    Headless/GUI Firefox automation browser for Blackboard scraping.
    Uses strictly Explicit Waits and provides DOM spatial comparison utilities.
    """

    def __init__(self, url: str, timeout: int = 20):
        self.url = url
        domain_match = re.findall(r"https://(\S*?)\.", url)
        self.domain = domain_match[0] if domain_match else ""
        self.default_timeout = timeout

        self.options = None
        self.driver = None

        self.current_term = "Fall 2026"
        self.results = {}

        self.wrapped_elements = {}

        self.resources = {}
        self.assignments = {}


        self.download_manager = DownloadManager()


    # ---------------------------------------------------------
    # Explicit Waiting Utilities
    # ---------------------------------------------------------

    def wait_until_page_loaded(self, timeout: int = None):
        """Explicitly waits until the document state reports 'complete'."""
        wait_time = timeout or self.default_timeout
        WebDriverWait(self.driver, wait_time).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

    def wait_for_element(self, by: By, locator: str, timeout: int = None, condition: str = "visible"):
        """
        Explicitly waits for an element to satisfy a condition before returning it.
        Supported conditions: 'visible', 'presence', 'clickable'.
        """
        wait_time = timeout or self.default_timeout
        wait = WebDriverWait(self.driver, wait_time)

        if condition == "visible":
            return wait.until(EC.visibility_of_element_located((by, locator)))
        elif condition == "presence":
            return wait.until(EC.presence_of_element_located((by, locator)))
        elif condition == "clickable":
            return wait.until(EC.element_to_be_clickable((by, locator)))
        else:
            raise ValueError(f"Unknown condition: {condition}")

    def wait_for_elements(self, by: By, locator: str, timeout: int = None, condition: str = "all_visible"):
        """
        Explicitly waits for multiple elements to load before returning them.
        Supported conditions: 'all_visible', 'all_present'.
        """
        wait_time = timeout or self.default_timeout
        wait = WebDriverWait(self.driver, wait_time)

        if condition == "all_visible":
            return wait.until(EC.visibility_of_all_elements_located((by, locator)))
        elif condition == "all_present":
            return wait.until(EC.presence_of_all_elements_located((by, locator)))
        else:
            raise ValueError(f"Unknown condition: {condition}")

    def get_element_text_when_ready(self, by: By, locator: str, timeout: int = None) -> str:
        """
        Explicitly waits for an element to be visible and to contain non-empty text,
        guaranteeing the element has fully rendered before data extraction.
        """
        wait_time = timeout or self.default_timeout
        wait = WebDriverWait(self.driver, wait_time)

        elem = wait.until(EC.visibility_of_element_located((by, locator)))
        wait.until(lambda d: len(elem.text.strip()) > 0)
        return elem.text.strip()

    # ---------------------------------------------------------
    # Relative DOM Ordering & Positional Methods
    # ---------------------------------------------------------

    # Determines if elem_a appears BEFORE elem_b in the document (DOM) flow.
    # Uses Node.compareDocumentPosition:
    #   Node.DOCUMENT_POSITION_FOLLOWING = 4 (elem_b follows elem_a)    
    def is_before(self, elem_a, elem_b) -> bool:
        
        script = """
            var position = arguments[0].compareDocumentPosition(arguments[1]);
            return (position & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
        """
        return bool(self.driver.execute_script(script, elem_a, elem_b))
    # Determines if elem_a appears AFTER elem_b in the document (DOM) flow.
    #         Uses Node.compareDocumentPosition:
    #           Node.DOCUMENT_POSITION_PRECEDING = 2 (elem_b precedes elem_a)
    def is_after(self, elem_a, elem_b) -> bool:
        
        script = """
            var position = arguments[0].compareDocumentPosition(arguments[1]);
            return (position & Node.DOCUMENT_POSITION_PRECEDING) !== 0;
        """
        return bool(self.driver.execute_script(script, elem_a, elem_b))

    # Detailed DOM relationship between elem_a and elem_b.
    # Returns one of: 'before', 'after', 'contains', 'contained_by', 'identical', or 'disconnected'.
    def compare_element_positions(self, elem_a, elem_b) -> str:
        script = """
            if (arguments[0] === arguments[1]) return 'identical';
            var pos = arguments[0].compareDocumentPosition(arguments[1]);
            if (pos & Node.DOCUMENT_POSITION_DISCONNECTED) return 'disconnected';
            if (pos & Node.DOCUMENT_POSITION_CONTAINED_BY) return 'contains';
            if (pos & Node.DOCUMENT_POSITION_CONTAINS) return 'contained_by';
            if (pos & Node.DOCUMENT_POSITION_FOLLOWING) return 'before';
            if (pos & Node.DOCUMENT_POSITION_PRECEDING) return 'after';
            return 'unknown';
        """
        return self.driver.execute_script(script, elem_a, elem_b)

    # ---------------------------------------------------------
    # Driver Configuration
    # ---------------------------------------------------------

    # gets firefox options for the headless browser use
    def get_headless_options(self) -> Options:
        options = Options()
        options.add_argument("--headless")
        options.add_argument("--profile")
        options.add_argument(PROFILE_DIR)
        return options
        
    # gets firefox options for the login or debug browser use
    def get_login_options(self) -> Options:
        options = Options()
        options.add_argument("--profile")
        options.add_argument(PROFILE_DIR)
        return options

    # loads the driver with either login or headless more
    def load_driver(self, mode: str = "login"):
        if mode == "headless":
            self.options = self.get_headless_options()

        elif mode == "login":
            self.options = self.get_login_options()

        else:
            self.options = Options()


        self.download_manager.append_download_options(self.options)

        self.options.add_argument("--start-maximized")

        self.driver = webdriver.Firefox(options=self.options)

        # Anti-detection hooks
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        self.driver.execute_script("Object.defineProperty(navigator, 'languages', {get: () => undefined})")

        

    # scrolls down the page
    def scroll_down_page(self):
        """Scrolls down by pressing the down arrow key."""
        body = self.driver.find_element(By.TAG_NAME, "body")
        body.send_keys(Keys.DOWN)

    # ---------------------------------------------------------
    # Navigation and Authentication
    # ---------------------------------------------------------

    # logs into onedrive and waits for user to complete
    def login(self):
        """Assists user in interactive login when sessions expire."""
        self.load_driver("login")
        self.driver.get(self.url)
        self.wait_until_page_loaded()

        print("[*] Waiting for manual login completion...")
        WebDriverWait(self.driver, 300).until(
            EC.url_contains("/ultra/course")
        )

        self.wait_until_page_loaded()
        print("[+] Logged in successfully!")
        self.close()


    # Gets courses from the courses page and returns the ones for the current semester
    def get_courses(self) -> dict:
        """
        Finds the term element matching self.current_term, identifies the next term 
        boundary, filters course elements situated between them, and extracts their data.
        """
        term_names = self.wait_for_elements(
            By.CLASS_NAME, "course-card-term-name", timeout=20, condition="all_present"
        )

        target_term = None
        next_term = None

        for i, term_elem in enumerate(term_names):

            term_text = (term_elem.text or term_elem.get_attribute("textContent") or "").strip()
            
            if term_text == self.current_term:
                target_term = term_elem
                if i + 1 < len(term_names):
                    next_term = term_names[i + 1]
                break

        if not target_term:
            print(f"[-] Term '{self.current_term}' was not found.")
            return {}

        all_course_elements = self.wait_for_elements(
            By.CLASS_NAME, "course-title", timeout=20, condition="all_present"
        )

        target_course_elements = []
        for elem in all_course_elements:
            after_target = self.is_after(elem, target_term)
            before_next = self.is_before(elem, next_term) if next_term else True

            if after_target and before_next:
                target_course_elements.append(elem)

        courses = {}
        for elem in target_course_elements:
            scroll_attempts = 0
            
            max_scrolls = 10 # fixed max scrolls not 100 
            
            while not elem.text.strip() and scroll_attempts < max_scrolls:
                self.scroll_down_page()
                
                time.sleep(0.3) # added some delay to let browser have some cpu
                
                scroll_attempts += 1

            text = (elem.text or elem.get_attribute("textContent") or "").strip()
            if text:
                courses[text] = elem

        return courses

    # Gets a string representation of the WebElement by selecting specific elements within 
    # the box and parsing text from the found child elements with the "textContent" attribute
    def _get_box_title(self, box) -> str:
        """Extracts the title/name for a given content or folder box."""
        try:
            self.driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", box)
        except Exception:
            pass

        # Try specific title/heading tags first
        for sel in ["[data-test-id*='title']", "h3", "h4", "a", "[class*='title']", "[class*='name']"]:
            try:
                elements = box.find_elements(By.CSS_SELECTOR, sel)
                for el in elements:
                    t = (el.text or el.get_attribute("textContent") or "").strip()
                    if t:
                        return t.replace("/", "-")
            except Exception:
                pass

        # Fallback to the first non-empty line of innerText
        raw_text = (box.text or box.get_attribute("textContent") or "").strip()
        for line in raw_text.splitlines():
            line_str = line.strip().replace("/", "-")
            if line_str:
                return line_str
        return "Untitled"



    # processes all the boxes in a single folder or path
    # boxes - containers found to sequentially parse through
    # current_path - used to keep track of a container's assosiated filepath in the download_manager and recursive calls
    # outer_boundary - used as a boundary for further container collection 
    def process_boxes(self, boxes, current_path, outer_boundary=None):
        resources = []
        time.sleep(2)
        i = 0
        while i < len(boxes):
            time.sleep(0.2)
            print("\n\n")
            # print(f"REP {i}")
            box = boxes[i]
            cp = f"{current_path}/{self._get_box_title(box)}"
            
            # skip processing this box if it is already in the results
            if cp in self.results.keys():
                self.results[cp] = box
                print(f"[+] Updating element in results {cp}")
            
            
            try:
                # TODO: this might help with scrolling down for folders
                # make sure element is visible
                try:
                    self.driver.execute_script(
                        "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", box
                    )
                except Exception:
                    pass


                # 1. Determine if it is a Content Item
                # makeStylescontentItem-10-2-918
                download_buttons = box.find_elements(By.CSS_SELECTOR, "[title*='More options for']")

                # 2. Determine if its an assignment
                duedates = box.find_elements(By.CSS_SELECTOR, "[class*='makeStylesgradeDetail']")
                
                # 3. Determine if it is a Folder
                svg_icons = box.find_elements(By.CSS_SELECTOR, "[class*='makeStylesparentItem']")

                # 4. Determine if its a valid container MAYBE IS EXTRANEOUS?
                svg_icons1 = box.find_elements(By.CSS_SELECTOR, "[class*='makeStylescontentItemContextArea']")

                # 5. Getermine if there is a link attached 
                link_elements = box.find_elements(By.CSS_SELECTOR, "[data-analytics-id='content.item.course.outline.courseContent.link']")

                # 6. determine if its a wrapped piece of content 
                wrapped = box.find_elements(By.CSS_SELECTOR, "[data-analytics-id*='content.item.coures.outline.document.link']")

                # DEBUG MESSGAGE:
                # print(self._get_box_title(box), " | (svg, download, duedates): ",  len(svg_icons), len(download_buttons), len(duedates), len(wrapped), " |")

                # checking if there is a due date within the container
                if len(duedates):
                    
                    assignment_path = f"{self._get_box_title(box)}"

                    # DEBUG MESSGAGE:                    
                    print(f"[+] Found Assignment: {assignment_path} ")

                    # get the link for the wrapped page 
                    links = box.find_elements(By.CSS_SELECTOR, "[href*='https://bridgew.blackboard.com/ultra/courses']")

                    # store it for wrapped content gathering later
                    if len(links):

                        # make new assignment
                        self.assignments[f"{current_path}/{assignment_path}"] = Assignment(
                            f"{DOWNLOAD_DIR}/{current_path}/{assignment_path}", 
                            self._get_box_title(duedates[0]),
                            links[0].get_attribute('href')
                        )

                        # add the link to the assignment page to the list of wrapped elements
                        self.wrapped_elements[f"{current_path}/{assignment_path}"] = links[0].get_attribute('href')

                    
                # checking for downloadable content within the container
                elif len(download_buttons) == 1:
                
                    # Log content element
                    content_title = self._get_box_title(box)
                    content_path = f"{content_title}"

                    # DEBUG MESSAGE:
                    print(f"  [+] Found Content: /{content_path}")

                    # update the results with the download button
                    self.results[content_path] = download_buttons[0]                    
                    
                    # check if the file is already in the download manager's files before downloading it
                    if not self.download_manager.contains(content_path):

                        # DEBUG MESSAGES:
                        # pprint(content_path_path) 
                        # pprint(current_path)
                        # pprint(self.download_manager.files)

                        self.download_new_file(download_buttons[0], content_title)
                        
                    else:
                        print(f"\n\n[+] Skipping {content_path}\n")


                # checking for wrapped content within the container
                elif len(wrapped):
                    # print(f"[+] Found wrapped content at: {wrapped[0].get_attribute('href')}")
                    self.wrapped_elements[f"{current_path}/{self._get_box_title(box)}"] = wrapped[0].get_attribute('href')


                # checking for a link element within the container
                elif len(link_elements):
                    print("[+] Found link element: ", link_elements[0].get_attribute('href'))
                    self.results[f"{current_path}/{self._get_box_title(box)}"] = link_elements[0].get_attribute("href")
                    
                    resources.append([str(self._get_box_title(box)), str(link_elements[0].get_attribute("href"))])

                # Checking for a folder within the container
                elif len(svg_icons) == 1 or (len(svg_icons1) and f"{self._get_box_title(box)}" not in str(self.download_manager.root_dir).split("/")):
                    
                    # Folder detected: determine next boundary in DOM
                    folder_name = f"{self._get_box_title(box)}"
                    print(f"[*] Processing folder: {folder_name}")

                    # get the next boundary to be used in the child content items
                    next_boundary = boxes[i + 1] if (i + 1 < len(boxes)) else outer_boundary

                    # get a snapshot of items prior to clicking the folder
                    before = self.driver.find_elements(By.CLASS_NAME, "click-to-invoke-container")

                    
                    # Check if already expanded
                    expand_elems = box.find_elements(By.CSS_SELECTOR, "[aria-expanded]")

                    # check if the found folder isnt alreadty expanded, REDUNDANT                    
                    is_expanded = bool(expand_elems and expand_elems[0].get_attribute("aria-expanded") == "true")

                    # check if the folder isnt already expanded
                    if not is_expanded:
                    
                        # Click folder to toggle expansion
                        try:
                            # DEBUG MESSAGE:
                            print(f"[+] Clicking folder {folder_name} now")

                            box.click()
                            
                        except Exception:
                            print("[-] Couldnt click folder")
                            self.driver.execute_script("arguments[0].click();", box)

                        # Wait for children to mount in DOM
                        try:
                            # DEBUG MESSAGE:
                            # print("finding remaining content items now")

                            # Find all newly expanded boxes that arent found priour to clicking the box
                            all_now = [c for c in self.driver.find_elements(By.CLASS_NAME, "click-to-invoke-container") if c not in before]

                            
                            # DEBUG FUNCTION:
                            def print_final(final):
                                for f in final:
                                    pprint(f"[FINAL]: {self._get_box_title(f)}")
                                else:
                                    print("--------------------------")


                            time.sleep(2)

                            # scroll down to find the end of the 
                            # expanded contents of the clicked folder
                            if next_boundary != None:
                                # DEBUG MESSAGES:
                                print_final(all_now)

                                print("\n")
                                
                                if outer_boundary != None:
                                    pprint(self._get_box_title(outer_boundary))
                                    
                                pprint(self._get_box_title(next_boundary))


                                # gets found elements that arent found prior to clicking the folder, that arent in the all_now and that is after the current box, before the next boundary and is not the current folder
                                next_now = [c for c in self.driver.find_elements(By.CLASS_NAME, "click-to-invoke-container") if c not in all_now and c not in before and self.is_after(c, box) and self.is_before(c, next_boundary) and self._get_box_title(c) != folder_name]

                                print_final(next_now)

                                if len(next_now) > 0:
                                    for c in next_now:
                                        try:
                                            self.driver.execute_script(
                                                "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", c
                                            )
                                        except Exception:
                                            pass

                                    
                                while len(next_now) > 0:
                                # while next_boundary not in all_now:
                                    # TEST CODE HERE:
                                    for c in next_now:
                                        try:
                                            self.driver.execute_script(
                                                "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", c
                                            )
                                        except Exception:
                                            pass

                                              
                                    all_now.extend(next_now)
                                        
                                    # gets found elements that arent found prior to clicking the folder, that arent in the all_now and that is after the current box, before the next boundary and is not the current folder
                                    next_now = [c for c in self.driver.find_elements(By.CLASS_NAME, "click-to-invoke-container") if c not in all_now and c not in before and self.is_after(c, box) and self.is_before(c, next_boundary) and self._get_box_title(c) != folder_name]
                                    
                                print_final(all_now)
                            

                        except TimeoutException:
                            print("[+] TIMOUT EXCEPTION WAS REACHED")
                            pass
                        
                    # pprint("\n[+] FINAL: ")
                    # print_final(all_now)
                    # all_now = self.driver.find_elements(By.CSS_SELECTOR, "[id*='folder-contents-']")
                
                    child_boxes = all_now

                    # do A final parse through all of the newly found containers
#                     for elem in all_now:
#                         try:
#                             # skip this element
#                             if elem == box or elem.id == box.id:
#                                 continue
#                                 
#                             # skip elements before 
#                             if not self.is_after(elem, box):
#                                 continue
# 
#                             # skip elements after next boundary
#                             if next_boundary:
#                                 try:
#                                     if not self.is_before(elem, next_boundary):
#                                         continue
#                                         
#                                 except StaleElementReferenceException:
#                                     pass
# 
#                             # if you made it this far add that content to the list        
#                             child_boxes.append(elem)
# 
#                         # skip stale elements
#                         except StaleElementReferenceException:
#                             continue

                    # if there were any child boxes found process those boxes under 
                    # an updated path and boundary
                    if child_boxes:

                        self.download_manager.make_new_directory(self.driver, folder_name)
                        print(f"[+] Discovered {len(child_boxes)} items in folder '{folder_name}'")
                        sub_path = f"{current_path}/{folder_name}"

                        # recursive case
                        self.process_boxes(child_boxes, sub_path, outer_boundary=next_boundary)

                        # time.sleep(3)
                        # after processing the other boxes, reset the 
                        # root directory for the download manager
                        self.download_manager.set_root(self.driver, f"{DOWNLOAD_DIR}/{current_path}")

                    else:
                        print(f"  [-] No items found inside folder '{folder_name}'")

                        
                # could not find the type of container that this box is
                else:
                    print("ERROR: ", self._get_box_title(box), " | (svg, download, duedates): ",  len(svg_icons), len(download_buttons), len(duedates), len(wrapped), len(svg_icons1), len(link_elements), " |")


            # stale element reference may mean that all of the boxes in 
            # this instance of process_boxes wouldnt be valid in the DOM     
            except StaleElementReferenceException:
                print(f"  [-] Stale element reference at index {i}, continuing...")
                print_exc()

                # cancel processing of remaining boxes
                return

            except Exception as e:
                print(f"  [-] Error processing content box: {e}")
                print_exc()

            # proccede to the next box
            i += 1


        # checks if any links were found in any of the processed boxes
        # and downloads them to the current path as "resources.txt"
        if len(resources):
            # DEBUG MESSAGES:
            print(f"\n[+] Successfully created resource for with {len(resources)} links found at {current_path}\n")
            # print("[+] DOWNLOADING RESOURCES NOW...")

            # for resource in resources:
            #     pprint(f"{resource[0]}  =>  {resource[1]}")
            #     
            # else:
            #     print("\n\n")
                
            # update resources table with the new resource
            self.resources[current_path] = Resources(f"{DOWNLOAD_DIR}/{current_path}", resources)

            # update 
            self.resources[current_path].content = resources
            self.resources[current_path].write_to_file()  



    # when a downloadable button content button(three dots) provide
    # it to this method here with the WebElement download button and 
    # the content path that it will be downloaded to.
    def download_new_file(self, download_button, content_path):

        # this will hold the next button to press before downloading
        next_buttons = []

        # click the download button
        download_button.click()

        # trying 3 strategies for collecting buttons
        try:
            next_buttons = self.wait_for_elements(
                By.CSS_SELECTOR, "[data-analytics-id='document.panel.row.block.block.file.downloadFile']", timeout=1, condition="all_present"
            )   
        except:
            # print("[-] Couldnt find first")
            
            try:
                next_buttons = self.wait_for_elements(
                    By.CSS_SELECTOR, "[data-analytics-id='components.directives.content-item-base.overflowMenu.global.download.link']", timeout=1, condition="all_present"
                )  
            except:
                # print("[-] Couldnt find next") 

                try:
                    # [data-analytics-id='fileViewer.downloadFile']
                    next_buttons = self.wait_for_elements(
                        By.CSS_SELECTOR, "[data-analytics-id='fileViewer.downloadFile']", timeout=1, condition="all_present"
                    )  
                except:
                    # DEBUG MESSGAGE
                    # print(f"\n[-] Couldnt find download button! found  buttons for {content_path}\n")

                    pass
        
                
        if len(next_buttons):
            #  DEBUG MESSGAGE:
            # print(f"[+] found {len(next_buttons)}  for {content_path}")

            # click the download button
            next_buttons[0].click()

            # update download manager's files hashtable and wait for content to finish
            self.download_manager.download_file(self.driver, content_path)
            self.download_manager.wait_for_download(content_path)
            print(f"[+] Successfully downloaded file!")

            # refresh the download manager's filesystem and give some cpu
            self.download_manager.refresh()
            time.sleep(2)


    
                    
    # gets content from a wrapped link found on blackboard
    def _get_wrapped(self, path, link):

        # DEBUG MESSAGES:
        # pprint(f"\n\n\n[+] DEBUG WRAPPED GETTING {link}     ->   {self.download_manager.root_dir}")
        # pprint(path)

        # get the link of wrapped content
        self.driver.get(link)

        # wait until page is loaded
        self.wait_until_page_loaded()

        try:
            WebDriverWait(self.driver, 10).until(EC.url_contains(link))
            print(f"\n[+] Driver successfully reached {self.driver.current_url}\n\n")

        except TimeoutException:
            print("[-] ERROR: Couldnt get wrapped link to {link}")


        else:
            # once the browser is at the link, scan the html for 
            # downloadable content items
            done = False
           
            try:
                while not done:
                    print("\n[+] waiting for wrapped content items now...\n")
                    wrapped_content = []

                    # Trying many strategies for parsing the wrapped content
                    try:
                    
                        # look for aria-label similar to "File"
                        wrapped_content = self.wait_for_elements(
                            By.CSS_SELECTOR, "[aria-label*='File']", timeout=3, condition="all_present"
                        )


                    # if none are present 
                    except TimeoutException:
                    
                        # Try to get View intructions button 
                        # there are many types of buttons, "View Submissons", "View attempt _", etc
                        # However, implimenting only this one seemed sufficient
                        buttons = []
                        
                        try:
                            buttons = self.wait_for_elements(
                                By.CSS_SELECTOR, "[analytics-id*='course.content.assessment.overview.']", timeout=1, condition="all_present"
                            )
                            
                        except TimeoutException:
                            # no buttons were found
                            print("[+] No downloadable content found here")
                            done = True
                            break
                            
                        else:
                            # found buttons to view instructions for wrapped content
                            # DEBUG MESSAGE:
                            # pprint(f"\n\n[+] Found {len(buttons)} to view instructions\n")

                            # go through each found button TO FIND THE CORRECT ONE
                            for button in buttons:
                                if self._get_box_title(button) == "View instructions":
                                    
                                    print(f"[+] Button: {self._get_box_title(button)} | {button.get_attribute('href')}")

                                    # opens the assignment and wait for redirect 
                                    button.click()
                                    self.wait_until_page_loaded()


                                    # after getting to the page, get wrapped content elements 
                                    # from the assignments page
                                    try:

                                        wrapped_content = self.wait_for_elements(
                                            By.CSS_SELECTOR, "[aria-label*='File']", timeout=3, condition="all_present"
                                        )
                                    
                                    except TimeoutException:
                                        # couldnt find content items within the assignment page
                                        print("[+] no content found for this assignment")
                                        done = True 
                                        break

                                    # base case to proccede further
                                    else:
                                        break
                                        
                            else:
                                # Couldnt find View instructions in button if the loop didnt break
                                print("[+] No downloadable content found here")
                                done = True
                                break

                    # Try to find instructions for this wrapped content
                    try:
                        # find containers with possible text content in them
                        icontent = self.wait_for_elements(
                            By.CSS_SELECTOR, "[class*='bb-editor-container']", timeout=1, condition="all_present"
                        )

                        #if found add the text to the browser's assignments instructions 
                        if len(icontent):
                        
                            # DEBUG MESSAGE:
                            # pprint(f"\n\n[+] DEBUG ++ FOUND ICONTENT\n\n")

                            for content in icontent:

                                # get all <p> elements within the container 
                                instructions = content.find_elements(By.TAG_NAME, 'p')
                            
                                if len(instructions):

                                    # DEBUG MESSAGE:
                                    # pprint(f"\n[+] FOUND {len(instructions)} P ELEMENTS")
                                    
                                    # if an assignment doesnt exist for this wrapped content
                                    # ie. didnt include a due date, then create one 
                                    if path not in self.assignments.keys():
                                        self.assignments[path] = Assignment(f"{DOWNLOAD_DIR}/{path}", "n/a")

                                    # add the instructions to the assignment
                                    self.assignments[path].instructions = f'{self.assignments[path].instructions}\n{"\n".join([self._get_box_title(i) for i in instructions if self._get_box_title(i) != "Untitled"])}'
                                    


                            # Once all instructions are collected, write them to a file
                            if self.assignments[path].instructions != "":
                                print("[+] Downloading assignment instructions now.")
                                self.assignments[path].write_to_file()

                                
                    except TimeoutException:
                        print("[+] Skipping assignments")
                        
                    except Exception as err:
                        print(f"[+] Instructions ERR - {err}")
                        traceback.print_exc()

                    
                    # attempting to parse alternative content boxes
                    try:
                        alt_content = self.wait_for_elements(
                            By.CLASS_NAME, "bb-editor-file-viewer", timeout=1, condition="all_present"
                        )

                        if len(alt_content):
                        
                            # DEBUG MESSAGE:
                            # pprint(f"\n\n\n[+] DEBUG - Found {len(alt_content)} ALT\n\n")
                            
                            # add alt content to wrapped elements if there arent any wrapped elements
                            if not len(wrapped_content):
                                wrapped_content = alt_content

                            # add alt elements that arent already in the wrapped
                            else:
                                # create a list of all wrapped content names
                                wrapped_names = []
                                
                                for e in wrapped_content:
                                    
                                    try:
                                        wrapped_names.append(self._get_box_title(e))
                                    except:
                                        continue

                                # for each new piece of content found, if the name isnt 
                                # already in the wrapped content, add it
                                for ac in alt_content:
                                
                                    # error checking for invalid content found
                                    try:
                                    
                                        nac = self._get_box_title(ac)
                                    
                                        if nac not in wrapped_names:
                                            pprint(f"[+] Added {nac} to the wrapped elements")
                                            wrapped_content.append(ac)
                                            wrapped_names.append(nac)
                                    except: 
                                        continue
                                        
                    except TimeoutException:
                        print("[-] Couldnt find alt content.")
                        
                        
                    except Exception as err:
                        pprint(f"\n[-] DEBUG - Couldnt find alt content\n{err}\n")
                        traceback.print_exc()

                                  
                    # check if there are any wrapped content boxes found 
                    # after the above strategies, start downloading them
                    if len(wrapped_content):

                        print(f"\n[+] found {len(wrapped_content)} content items at {link}\n\n")
                        offset = 0
                        # try to parse download button for each piece of valid content found
                        for i in range(len(wrapped_content)):
                            content = wrapped_content[i]
                            
                            try:
                                # content_path = f"{path}/{self._get_box_title(content)}"
                                content_path = f"{self._get_box_title(content)}"
                                alt_path = sub(r"\(\d\)", "", content_path)

                                # need to update the offset for download buttons of the 
                                # wrapped content if one of them is Untitled
                                if "Untitled" in content_path:
                                    offset += 1
                                    
                                # Check if the content found isnt already in the download_manager's files 
                                elif not self.download_manager.contains(content_path.strip()) and not self.download_manager.contains(alt_path.strip()):
                                
                                    # DEBUG MESSAGES:
                                    # pprint(alt_path)
                                    # pprint(content_path)
                                    # pprint(str(self.download_manager.root_dir))
                                    # pprint(self.download_manager.files)
    
                                    # print(f"\n[+] Trying to target {content_path} now!\n")


                                    # find download buttons with the two outlined trategies
                                    dbuttons = content.find_elements(By.CSS_SELECTOR, "[data-analytics-id='document.panel.row.block.block.file.action.menu']")

                                    # found a button with the the above strategy                        
                                    if len(dbuttons):
                                        # DEBUG MESSAGE:
                                        # print(f"[+] found button {len(dbuttons)}")

                                        # download the content from the first found button element
                                        self.download_new_file(dbuttons[0], content_path)

                                    # if there arent any download buttons found with the above strategy
                                    else:
                                        # DEBUG MESSAGE:
                                        # print("[+] Trying alt strategy now")
                                        
                                        dbuttons = self.driver.find_elements(By.CSS_SELECTOR, "[data-analytics-id='fileViewer.action.menu']")

                                        if len(dbuttons):
                                            # DEBUG MESSAGE:                                        
                                            # print(f"[+] Found {len(dbuttons)} of alternate buttons")

                                            # calculate button offset 
                                            if len(dbuttons) > (i - offset):
                                                
                                                self.download_new_file(dbuttons[i - offset], content_path)
                                            else:
                                            
                                                self.download_new_file(dbuttons[0], content_path)
                                                
                                        else:
                                            print(f"[+] Couldnt find button")
                                else:
                                    print(f"[+] Skipping {content_path}")
                                    

                            except StaleElementReferenceException:
                                break
                                
                            except Exception as err:
                                print(f"[-] ERROR - {err}")
                                traceback.print_exc()
                                done = True
                                break

                        # base case break the loop
                        else:
                            done = True
                    
            except KeyboardInterrupt:
                print(f"[+] Skipping this {path} for now")

            except Exception as err:
                print(f"[+] ERROR - {err}")
                traceback.print_exc()
            
                    
    def get_wrapped(self):
        
        
        for wrapped, link in self.wrapped_elements.items(): 

            link_mo = "/".join(wrapped.split("/")[:-1])

            final_dir = wrapped.split("/")[-1]

            # DEBUG MESSAGE:
            # pprint(f"[+] DEBUG WRAPPED --  ROOT: {link_mo} | NEW: DIR: {final_dir}")
            
            self.download_manager.set_root(self.driver, f"{DOWNLOAD_DIR}/{link_mo}")
            self.download_manager.make_new_directory(self.driver, final_dir)
            
            self._get_wrapped(wrapped, link)
            
    

        
    # get content from a course page
    def get_content(self, course_name):
        """
        Recursively discovers all folders and content items within a course.
        Returns:
            dict: { <content/by/path>: <WebElement of content download button> }
        """
        print(f"\n\n[+] GETTING content from {course_name} now...")
        initial_boxes = {}


        self.download_manager.make_new_directory(self.driver, course_name)
        

        # Gets content items from the page
        def get_containers():       
            return self.wait_for_elements(
                By.CLASS_NAME, "content-list-item", timeout=20, condition="all_present"
            )

                    
        try:
            initial_boxes = get_containers()
            # DEBUG MESSGAE
            # print(f"[+] Found {len(initial_boxes)} Boxes!")
            
        except TimeoutException:
            print(f"[-] No content boxes found for course: {course_name}")
            return results

            
        # Start traversal at root course level
        # self.process_boxes(initial_boxes, course_name)

        
       

        prev_boxes = initial_boxes
        

        self.scroll_down_page()
        self.wait_until_page_loaded()

        
        # self.download_manager.make_new_directory(self.driver, course_name)
        # get next content containers that have been loaded on the page
        next_boxes = [c for c in get_containers() if self.is_after(c, prev_boxes[-1]) and self.compare_element_positions(c, prev_boxes[-1]) != "within"]
        # print(f"[+] Found {len(next_boxes)} boxes remaining after {self._get_box_title(prev_boxes[-1])}")

        # until there arent any more boxes to find
        while len(next_boxes) > 0:
            
            self.scroll_down_page()
            self.wait_until_page_loaded()

            # extend previous boxes with found ones 
            prev_boxes.extend(next_boxes) 

            # get all boxes after the last box in prev_boxes
            next_boxes = [c for c in get_containers() if self.is_after(c, prev_boxes[-1]) and self.compare_element_positions(c, prev_boxes[-1]) != "within"]

            # DEBUG MESSAGE:
            # print(f"[+] Found {len(next_boxes)} boxes remaining after {self._get_box_title(prev_boxes[-1])}")
            
        print(f"\n\n\n[_] Finishing now {course_name}\n\n\n")

        self.process_boxes(prev_boxes, course_name)
        

        if len(self.wrapped_elements):
            self.get_wrapped()

        # if len(self.assignments):
        #     self.get_assignments()
        #     
        return initial_boxes


    # start the main process
    def start(self):

        # load the headless driver
        self.load_driver("headless")
        
        # get the courses url and wait until the page loads
        self.driver.get(self.url)
        self.wait_until_page_loaded()

        try:
            WebDriverWait(self.driver, 10).until(EC.url_contains("/ultra/course"))
            print(f"[+] Driver successfully reached {self.driver.current_url}")

        except TimeoutException:
        
            # of the url didnt work, the user will login
            print("[-] Not authenticated. Initiating manual login...")
            self.close()
            self.login()

            # restart the main process
            self.start()
            return

        # get the courses web elements for this semester
        courses = self.get_courses()

        # DEBUG MESSAGE:        
        print(f"[+] Found {len(courses)} courses:")
        for name, elem in courses.items():
            print(f"  - {name}")
        print(f"[+] ----------------------------")


        finished_courses = []


        while len(finished_courses) < len(courses):
        # while len(finished_courses) < 1: # DEBUG: course isolation
        
            for k, v in courses.items():
                if k not in finished_courses:
                    # if k.strip() == "COMP 390-004 Software Engineering F26": # DEBUG: course isolation
                    
                    print(f"[+] Clicking {k} now.")
                    course = v
                    course_name = k

                    # focus on course element
                    try:
                        self.driver.execute_script(
                            "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", course
                        )
                    except Exception:
                        pass

                    # click on the course and wait for the page to load
                    course.click()

                    try:
                        WebDriverWait(self.driver, 10).until(EC.url_contains("/ultra/courses/_"))
                    except Exception:
                        print(f"[-] Could not get new course {course_name}")
                        self.close()
                        return
                        
                    else:

                        
                        # after loading the page, get content from it
                        content = self.get_content(course_name)

                        # DEBUG MESSAGE
                        print("\n\n-----------------------------------------------------\n\n")
                        print(f"\n[+] Total items found for {course_name}: {len(content)}")
                        for content_path in self.results.keys():
                            print(f"[+] {content_path}")
                        print("\n\n-----------------------------------------------------\n\n")

                        # set the download manager's root directory                      
                        self.download_manager.set_root(self.driver, f"{DOWNLOAD_DIR}")

                        time.sleep(2)

                    # add the course_name to the list of finished courses
                    finished_courses.append(course_name)

                    # reset course content variables
                    self.wrapped_elements = {}
                    self.assignments = {}
                    self.resources = {}

                    print(f"[+] finished course {course_name}")
                    break


            # reset the course content boxes
            self.driver.get(self.url)
            
            self.wait_until_page_loaded()
            
            try:
                WebDriverWait(self.driver, 10).until(EC.url_contains("/ultra/course"))
                print(f"[+] Driver successfully reached {self.driver.current_url}")
            except TimeoutException:
                print("[-] ERROR -  Couldnt go back to origin page!!!")
                return

            else:
                courses = self.get_courses()


    # ---------------------------------------------------------
    # Teardown
    # ---------------------------------------------------------

    # close the driver 
    def close(self):
        if self.driver:
            try:
                print("[*] Quitting driver...")
                self.driver.quit()
            except Exception:
                pass
            finally:
                self.driver = None


                
    # start the main functionality of the driver
    def main(self):
        print("\n=== STARTING SCRAPER ===\n")
        try:
            self.start()
        except Exception as err:
            print_exc()
            print(f"\n[ ERROR ]: {err}")
        finally:
            self.close()
        print("\n=== SESSION COMPLETE ===\n")


if __name__ == "__main__":
    browser = Browser("https://bridgew.blackboard.com/ultra/course")
    browser.main()
