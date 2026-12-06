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
PROFILE_DIR ="/home/cecilia/.cache/mozilla/firefox/e6gy67yk.Blackboard"
DOWNLOAD_DIR = "/home/cecilia/COMP390-BlackboardWebscraper/downloads"

class DownloadManager:
    def __init__(self):
        
        self.root_dir = Path(DOWNLOAD_DIR).expanduser().resolve()
        
        self.files = {}
        self.refresh()

    def refresh(self):
        """Recursively enumerate files and rebuild the hashtable."""

        # self.files.clear()

        if not self.root_dir.exists():
            os.makedirs(self.root_dir, exist_ok=True)
            return 

        for file in self.root_dir.rglob("*"):

            if file.is_file():
                full_path = str(file.resolve())
                self.files[sub(r"\(\d\)", "", full_path)] = True

        return self.files

    def contains(self, filepath):
        """Check whether a file exists in the index."""
        # print(f"\n\n\nDEBUG: \n{str(Path(self.root_dir / filepath).resolve())} \n IN FILES?\n\n\n")
        # pprint(str(Path(self.root_dir / filepath).resolve()) in self.files.keys())
        return str(Path(self.root_dir / filepath).resolve()) in self.files.keys()

    def add(self, filepath):
        """Add a file path to the hashtable."""

        path = Path(filepath).resolve()

        if path.is_file():
            self.files[str(path)] = True

    def remove(self, filepath):
        """Remove a file path from the hashtable."""

        self.files.pop(str(Path(filepath).resolve()), None)

    # adds download 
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

class Resources:
    def __init__(self, path, content):
        self.path = path
        self.content = []

    def write_to_file(self):
        with open(f"{self.path}/resources.txt", "w") as rfile:
            content_str = "Resources:\n"
        
            for content in self.content:
                content_str = f"{content_str}\n{content[0]} => {content[1]}"
            
            rfile.write(content_str)
        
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

    def is_before(self, elem_a, elem_b) -> bool:
        """
        Determines if elem_a appears BEFORE elem_b in the document (DOM) flow.
        Uses Node.compareDocumentPosition:
          Node.DOCUMENT_POSITION_FOLLOWING = 4 (elem_b follows elem_a)
        """
        script = """
            var position = arguments[0].compareDocumentPosition(arguments[1]);
            return (position & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
        """
        return bool(self.driver.execute_script(script, elem_a, elem_b))

    def is_after(self, elem_a, elem_b) -> bool:
        """
        Determines if elem_a appears AFTER elem_b in the document (DOM) flow.
        Uses Node.compareDocumentPosition:
          Node.DOCUMENT_POSITION_PRECEDING = 2 (elem_b precedes elem_a)
        """
        script = """
            var position = arguments[0].compareDocumentPosition(arguments[1]);
            return (position & Node.DOCUMENT_POSITION_PRECEDING) !== 0;
        """
        return bool(self.driver.execute_script(script, elem_a, elem_b))

    def compare_element_positions(self, elem_a, elem_b) -> str:
        """
        Detailed DOM relationship between elem_a and elem_b.
        Returns one of: 'before', 'after', 'contains', 'contained_by', 'identical', or 'disconnected'.
        """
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

    def get_headless_options(self) -> Options:
        options = Options()
        options.add_argument("--headless")
        options.add_argument("--profile")
        options.add_argument(PROFILE_DIR)
        return options

    def get_login_options(self) -> Options:
        options = Options()
        options.add_argument("--profile")
        options.add_argument(PROFILE_DIR)
        return options

    def load_driver(self, mode: str = "login"):
        """Initializes the Firefox WebDriver in 'headless' or 'login' mode."""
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

        

        
    def scroll_down_page(self):
        """Scrolls down by pressing the down arrow key."""
        body = self.driver.find_element(By.TAG_NAME, "body")
        body.send_keys(Keys.DOWN)

    # ---------------------------------------------------------
    # Navigation and Authentication
    # ---------------------------------------------------------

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
            print(term_text)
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

#     def get_wrapped_content(self, box, path):
#         print(f"[+] Getting wrapped content for {path} now...")
#         box.click()
#         self.wait_until_page_loaded()
#         
#         self.process_boxes(self.wrapped_content, path)
#             
#         
#         self.driver.back()
# 
#         self.wait_until_page_loaded()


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
                # Ensure element is visible in view
                try:
                    self.driver.execute_script(
                        "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", box
                    )
                except Exception:
                    pass

                    

                # 1. Determine if it is a Content Item
                # makeStylescontentItem-10-2-918
                download_buttons = box.find_elements(By.CSS_SELECTOR, "[title*='More options for']")
                # presentation
                # if not download_buttons:
                #     download_buttons = box.find_elements(By.CSS_SELECTOR, "[class*='contentItemContextArea']")
                duedates = box.find_elements(By.CSS_SELECTOR, "[class*='makeStylesgradeDetail']")
                
                # 2. Determine if it is a Folder
                # PREV: [class*='makeStylesstrokeIcon']
                # [class='makeStylesparentItem-0-2-980']
                svg_icons = box.find_elements(By.CSS_SELECTOR, "[class*='makeStylesparentItem']")

                # 3. Determine if its a valid container
                svg_icons1 = box.find_elements(By.CSS_SELECTOR, "[class*='makeStylescontentItemContextArea']")

                # 4. Getermine if there is a link attached 
                link_elements = box.find_elements(By.CSS_SELECTOR, "[data-analytics-id='content.item.course.outline.courseContent.link']")

                # 5. determine if its a wrapped piece of content 
                wrapped = box.find_elements(By.CSS_SELECTOR, "[data-analytics-id*='content.item.coures.outline.document.link']")

                
                # print(self._get_box_title(box), " | (svg, download, duedates): ",  len(svg_icons), len(download_buttons), len(duedates), len(wrapped), " |")

                # checking if there is a due date within the container
                if len(duedates):
                    print(f"[+] Found Assignment: {self._get_box_title(box)} ")
                    assignment_path = f"{self._get_box_title(box)}"
                    # self.results[assignment_path] = None
                    # print("ERROR: ", self._get_box_title(box), " | (svg, download, duedates): ",  len(svg_icons), len(download_buttons), len(duedates), len(wrapped), len(svg_icons1), len(link_elements), " |")
                    # self.assignments[assignment_path] = 

                    # get the link for the wrapped page 
                    links = box.find_elements(By.CSS_SELECTOR, "[href*='https://bridgew.blackboard.com/ultra/courses']")

                    # store it for wrapped content gathering later
                    if len(links):

                        # make now assignment
                        self.assignments[f"{current_path}/{assignment_path}"] = Assignment(
                            f"{DOWNLOAD_DIR}/{current_path}/{assignment_path}", 
                            self._get_box_title(duedates[0]),
                            links[0].get_attribute('href')
                        )
                        
                        self.wrapped_elements[f"{current_path}/{assignment_path}"] = links[0].get_attribute('href')

                    
                # checking for downloadable content within the container
                elif len(download_buttons) == 1:
                    # Log content element
                    content_title = self._get_box_title(box)
                    content_path = f"{content_title}"
                    self.results[content_path] = download_buttons[0]
                    print(f"  [+] Found Content: /{content_path}")

                    file_path = sub(r"\(\d\)", "", content_title)
                    
                    if not self.download_manager.contains(file_path) and not self.download_manager.contains(content_path):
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
                    
                    resources.append([self._get_box_title(box), link_elements[0].get_attribute("href")])

                # Checking for a folder within the container
                elif len(svg_icons) == 1 or (len(svg_icons1) and f"{self._get_box_title(box)}" not in str(self.download_manager.root_dir).split("/")):
                    
                    # Folder detected: determine next boundary in DOM
                    folder_name = f"{self._get_box_title(box)}"
                    print(f"[*] Processing folder: {folder_name}")
                    
                    self.download_manager.make_new_directory(self.driver, folder_name)
                    print("\n\n")
                    next_boundary = boxes[i + 1] if (i + 1 < len(boxes)) else outer_boundary
                    before = self.driver.find_elements(By.CLASS_NAME, "click-to-invoke-container")
                    # before_count = len(self.driver.find_elements(By.CSS_SELECTOR, "[id*='folder-contents']"))
                    pprint(next_boundary)
                    # Check if already expanded
                    expand_elems = box.find_elements(By.CSS_SELECTOR, "[aria-expanded]")
                    is_expanded = bool(expand_elems and expand_elems[0].get_attribute("aria-expanded") == "true")

                    if not is_expanded:
                        # Click folder to toggle expansion
                        try:
                            print(f"[+] Clicking folder now")
                            box.click()
                        except Exception:
                            print("[-] Couldnt click folder")
                            self.driver.execute_script("arguments[0].click();", box)

                        # Wait for children to mount in DOM
                        try:
                            print("waiting for new content to load")
                            # WebDriverWait(self.driver, 5).until(
                            #     lambda d: len(d.find_elements(By.CLASS_NAME, "click-to-invoke-container")) > before_count or
                            #               (expand_elems and expand_elems[0].get_attribute("aria-expanded") == "true")
                            # )
                            # WebDriverWait(self.driver, 5).until(
                            #     lambda d: len(d.find_elements(By.CSS_SELECTOR, "[id*='folder-contents']")) > before_count or
                            #         (expand_elems and expand_elems[0].get_attribute("aria-expanded") == "true")
                            # )
                       # 
                       #   except TimeoutException:
                       #      pass
                       #  time.sleep(0.5)

                       
                            # print("finding remaining content items now")
                            # Find all newly expanded boxes strictly between `box` and `next_boundary`
                            all_now = [c for c in self.driver.find_elements(By.CLASS_NAME, "click-to-invoke-container") if c not in before and self._get_box_title(c) != folder_name]
                            
                            
                            def print_final(final):
                                for f in final:
                                    pprint(f"[FINAL]: {self._get_box_title(f)}")
                                else:
                                    print("--------------------------")

                            # if i < len(boxes):        
        #                     self.scroll_down_page()
        #                     self.wait_until_page_loaded()
        #                     time.sleep(2)
        #                     
        # 
        #                     self.scroll_down_page()
        #                     self.wait_until_page_loaded()
                            time.sleep(2)
                            if next_boundary != None:
                                print_final(all_now)
                                print("\n")
                                if outer_boundary != None:
                                    pprint(self._get_box_title(outer_boundary))
                                pprint(self._get_box_title(next_boundary))
                                if len(all_now) > 10:
                                    for i in range(4):
                                        time.sleep(0.3)
                                        self.scroll_down_page()
                                    
                                self.wait_until_page_loaded()
                                next_now = [c for c in self.driver.find_elements(By.CLASS_NAME, "click-to-invoke-container") if c not in all_now and self.is_after(c, box) and self.is_before(c, next_boundary) and self._get_box_title(c) != folder_name]
                                print_final(next_now)
                                while len(next_now) > 0:
             
                                    self.scroll_down_page()            
                                    time.sleep(0.3)

                                    all_now.extend(next_now)

                                    
                                    
                                    next_now = [c for c in self.driver.find_elements(By.CLASS_NAME, "click-to-invoke-container") if c not in all_now and self.is_after(c, box) and self.is_before(c, next_boundary) and self._get_box_title(c) != folder_name]
                                print_final(all_now)
# , timeout=10, condition="all_present"
                            

                        except TimeoutException:
                            print("[+] TIMOUT EXCEPTION WAS REACHED")
                            pass
                        
                    # pprint("\n[+] FINAL: ")
                    # print_final(all_now)
                    # all_now = self.driver.find_elements(By.CSS_SELECTOR, "[id*='folder-contents-']")
                
                    child_boxes = []
                    for elem in all_now:
                        try:
                            
                            if elem == box or elem.id == box.id:
                                continue
                            if not self.is_after(elem, box):
                                continue
                            if next_boundary:
                                try:
                                    if not self.is_before(elem, next_boundary):
                                        continue
                                except StaleElementReferenceException:
                                    pass
                            child_boxes.append(elem)
                        except StaleElementReferenceException:
                            continue
                        
                    if child_boxes:
                        print(f"[+] Discovered {len(child_boxes)} items in folder '{folder_name}'")
                        sub_path = f"{current_path}/{folder_name}"
                        if folder_name == "GitHub":
                            print("\n\n[+] GITHUB DEBUG!\n")
                            pprint(f"[+] Current Boudary: {self._get_box_title(outer_boundary)} ")
                            pprint(f"[+] Next Boundary: {self._get_box_title(next_boundary)} | {len(boxes)}")
                            for cb in child_boxes:
                                pprint(f"[+] {self._get_box_title(cb)}")

                            for b in boxes:
                                pprint(f"[+] {self._get_box_title(b)}")

                            print("\n")
                        self.process_boxes(child_boxes, sub_path, outer_boundary=next_boundary)

                        # time.sleep(3)
                        self.download_manager.set_root(self.driver, f"{DOWNLOAD_DIR}/{current_path}")
                    else:
                        print(f"  [-] No items found inside folder '{folder_name}'")

                        
                # could not find the type of container that this box is
                else:
                    print("ERROR: ", self._get_box_title(box), " | (svg, download, duedates): ",  len(svg_icons), len(download_buttons), len(duedates), len(wrapped), len(svg_icons1), len(link_elements), " |")


                    
            except StaleElementReferenceException:
                print(f"  [-] Stale element reference at index {i}, continuing...")
                print_exc()
                return
                
            except Exception as e:
                print(f"  [-] Error processing content box: {e}")
                print_exc()
            i += 1

        if len(resources):
            print(f"\n[+] Successfully created resource for {current_path}\n")
            self.resources[current_path] = Resources(f"{DOWNLOAD_DIR}/{current_path}", resources)
            print("[+] DOWNLOADING RESOURCES NOW...")

            pprint(self.resources[current_path].content)
            self.resources[current_path].write_to_file()  



    def download_new_file(self, download_button, content_path):
        download_button.click()

        # self.wait_until_page_loaded()
        # [data-analytics-id='components.directives.content-item-base.overflowMenu.global.download.link']
        next_buttons = []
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
                    print(f"\n[-] Couldnt find download button! found no buttons for {content_path}\n")
        
        
        if len(next_buttons):
            print(f"[+] found {len(next_buttons)}  for {content_path}")
        
            next_buttons[0].click()
                             
            self.download_manager.download_file(self.driver, content_path)
            self.download_manager.wait_for_download(content_path)
            print(f"[+] Successfully downloaded file!")
            
            self.download_manager.refresh()
            time.sleep(2)


    
                    

    def _get_wrapped(self, path, link):

        # TODO:
        #   . check for instructions button button   
        #   . write other information such as title due date and misc info into a file
        #   . 
        print("\n\n\n")
        pprint(f"[+] DEBUG WRAPPED GETTING {link}     ->   {self.download_manager.root_dir}")
        pprint(path)
        pprint(self.assignments.keys())

        # return
        self.driver.get(link)
        self.wait_until_page_loaded()
        
        try:
            WebDriverWait(self.driver, 10).until(EC.url_contains(link))
            print(f"\n[+] Driver successfully reached {self.driver.current_url}\n\n")

        except TimeoutException:
            print("[-] ERROR: Couldnt get wrapped link to {link}")


        else:
            done = False
           
            try:
                while not done:
                    print("\n[+] waiting for wrapped content items now...\n")
                    wrapped_content = []
                    try:
                        wrapped_content = self.wait_for_elements(
                            By.CSS_SELECTOR, "[aria-label*='File']", timeout=3, condition="all_present"
                        )


                    # selenium.common.exceptions.TimeoutException
                    except TimeoutException:
                        # get intructions button 
                        
                        buttons = []
                        try:
                            buttons = self.wait_for_elements(
                                By.CSS_SELECTOR, "[analytics-id*='course.content.assessment.overview.']", timeout=1, condition="all_present"
                            )
                        except TimeoutException:
                            print("[+] No downloadable content found here")
                            done = True
                            break
                            
                        else:
                            pprint(f"\n\n[+] Found {len(buttons)} to view instructions\n")
                            for button in buttons:
                                print(f"[+] Button: {self._get_box_title(button)} | {button.get_attribute('href')}")
                                if self._get_box_title(button) == "View instructions":
                                
                                    button.click()

                                    self.wait_until_page_loaded()

                                    try:
                                    
                                        wrapped_content = self.wait_for_elements(
                                            By.CSS_SELECTOR, "[aria-label*='File']", timeout=3, condition="all_present"
                                        )
                                        
                                    except TimeoutException:
                                        print("[+] no files found")
                                        done = True 
                                        break

                                    # BASE CASE of for loop
                                    else:


                                        
                                        
                                            
                                        
                                        icontent = self.wait_for_elements(
                                            By.CSS_SELECTOR, "[class*='bb-editor-container']", timeout=1, condition="all_present"
                                        )

                                        if len(icontent):
                                            pprint(f"\n\n[+] DEBUG ++ FOUND ICONTENT\n\n")
                                            for content in icontent:
                                                
                                                
                                                            
                                                instructions = content.find_elements(By.TAG_NAME, 'p')
                                            
                                                if len(instructions):
                                                    pprint(f"\n[+] FOUND {len(instructions)} P ELEMENTS")
                                                    if path not in self.assignments.keys():
                                                        self.assignments[path] = Assignment(f"{DOWNLOAD_DIR}/{path}", "n/a")
                                                    
                                                    self.assignments[path].instructions = f'{self.assignments[path].instructions}\n{"\n".join([self._get_box_title(i) for i in instructions if self._get_box_title(i) != "Untitled"])}'
                                                    


                                            if self.assignments[path].instructions != "":
                                                print("[+] DOWNLOADING ASSIGNMENT INSTRUCTIONS NOW")
                                                self.assignments[path].write_to_file()
                                    
                                        break
                                        
                            else:
                                print("[+] ALL BUTTONS -  No downloadable content found here")
                                done = True
                                break

                    try:
                        icontent = self.wait_for_elements(
                            By.CSS_SELECTOR, "[class*='bb-editor-container']", timeout=1, condition="all_present"
                        )

                        if len(icontent):
                            pprint(f"\n\n[+] DEBUG ++ FOUND ICONTENT\n\n")
                            for content in icontent:
                                
                                
                                            
                                instructions = content.find_elements(By.TAG_NAME, 'p')
                            
                                if len(instructions):
                                    pprint(f"\n[+] FOUND {len(instructions)} P ELEMENTS")
                                    if path not in self.assignments.keys():
                                        self.assignments[path] = Assignment(f"{DOWNLOAD_DIR}/{path}", "n/a")
                                    
                                    self.assignments[path].instructions = f'{self.assignments[path].instructions}\n{"\n".join([self._get_box_title(i) for i in instructions if self._get_box_title(i) != "Untitled"])}'
                                    


                            if self.assignments[path].instructions != "":
                                print("[+] DOWNLOADING ASSIGNMENT INSTRUCTIONS NOW")

                                self.assignments[path].write_to_file()


                    except TimeoutException:
                        print("[+] Skipping assignments")
                        
                    except Exception as err:
                        print("[+] Instructions ERR - {err}")
                        traceback.print_exc()

                    
                    # attempting to parse alternative content boxes
                    
                    try:
                        alt_content = self.wait_for_elements(
                            By.CLASS_NAME, "bb-editor-file-viewer", timeout=1, condition="all_present"
                        )

                        if len(alt_content):
                        
                            pprint(f"\n\n\n[+] DEBUG - Found {len(alt_content)} ALT\n\n")
                            
                            # add alt content to wrapped elements if there arent any wrapped elements
                            if not len(wrapped_content):
                                wrapped_content = alt_content

                            # add alt elements that arent already in the wrapped
                            else:
                                
                                wrapped_names = []
                                for e in wrapped_content:

                                    try:
                                        wrapped_names.append(self._get_box_title(e))
                                    except:
                                        continue

                                
                                for ac in alt_content:
                                    try:
                                        nac = self._get_box_title(ac)
                                    
                                        if nac not in wrapped_names:
                                            pprint(f"[+] Added {nac} to the wrapped elements")
                                            wrapped_content.append(ac)
                                            wrapped_names.append(nac)
                                    except: 
                                        continue
                                        
                    except TimeoutException:
                        print("[-] DEBUG - Couldnt find alt content.")
                        
                    except Exception as err:
                        pprint(f"\n[-] DEBUG - Couldnt find alt content\n{err}\n")
                        traceback.print_exc()
                        print("\n----------------------------------------------\n")       
                    # else:
                        # wrapped_content.extent(alt_content)
                                  
                    # check if there are any wrapped conte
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
                                
                                # pprint(self.download_manager.files)
                                if "Untitled" not in content_path and (not self.download_manager.contains(content_path.strip()) and not self.download_manager.contains(alt_path.strip())):
                                    pprint(alt_path)
                                    pprint(content_path)
                                    pprint(str(self.download_manager.root_dir))
                                
                                    print(f"\n[+] Trying to target {content_path} now!\n")
                                    dbuttons = content.find_elements(By.CSS_SELECTOR, "[data-analytics-id='document.panel.row.block.block.file.action.menu']")
                        
                                    if len(dbuttons):
                                        print(f"[+] found button {len(dbuttons)}")
                                    
                                        self.download_new_file(dbuttons[0], content_path)
                                        
                                    else:
                                        print("[+] Trying alt strategy now")
                                        dbuttons = self.driver.find_elements(By.CSS_SELECTOR, "[data-analytics-id='fileViewer.action.menu']")
                                        if len(dbuttons):
                                            print(f"[+] Found {len(dbuttons)} of alternate buttons")

                                            # TESTING NEW LOGIC: i
                                            if len(dbuttons) > (i - offset):
                                                print("\n[+] TESTING NEW LOGIC HERE\n")
                                                self.download_new_file(dbuttons[i - offset], content_path)
                                            else:
                                                self.download_new_file(dbuttons[0], content_path)


                                                
                                        else:
                                            
                                            print(f"[+] Couldnt find button")
                                else:
                                    if "Untitled" in content_path:
                                        print("[+] Updating offset!\n")
                                        offset += 1
                                        
                                    print(f"[+] Skipping {content_path}")
                                    

                            except StaleElementReferenceException:
                                break
                                
                            except Exception as err:
                                print(f"[-] ERROR - {err}")
                                traceback.print_exc()
                                done = True
                                break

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
            pprint(f"[+] DEBUG WRAPPED --  ROOT: {link_mo} | NEW: DIR: {final_dir}")
            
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
        
        
        def get_containers():       
            return self.wait_for_elements(
                By.CLASS_NAME, "content-list-item", timeout=20, condition="all_present"
            )

                    
                

        try:
            initial_boxes = get_containers()

            print(f"[+] Found {len(initial_boxes)} Boxes!")
            
        except TimeoutException:
            print(f"[-] No content boxes found for course: {course_name}")
            return results

            
        # Start traversal at root course level
        # self.process_boxes(initial_boxes, course_name)

        
       

        prev_boxes = initial_boxes
        

        self.scroll_down_page()
        self.wait_until_page_loaded()

        
        # self.download_manager.make_new_directory(self.driver, course_name)
        next_boxes = [c for c in get_containers() if self.is_after(c, prev_boxes[-1]) and self.compare_element_positions(c, prev_boxes[-1]) != "within"]
        print(f"[+] Found {len(next_boxes)} boxes remaining after {self._get_box_title(prev_boxes[-1])}")

        # return initial_boxes

        
        while len(next_boxes) > 0:
            
            
            self.scroll_down_page()
            self.wait_until_page_loaded()

            prev_boxes.extend(next_boxes) 

            next_boxes = [c for c in get_containers() if self.is_after(c, prev_boxes[-1]) and self.compare_element_positions(c, prev_boxes[-1]) != "within"]
            print(f"[+] Found {len(next_boxes)} boxes remaining after {self._get_box_title(prev_boxes[-1])}")
            
        print(f"\n\n\n[_] Finishing now {course_name}\n\n\n")

        self.process_boxes(prev_boxes, course_name)
        

        if len(self.wrapped_elements):
            self.get_wrapped()

        # if len(self.assignments):
        #     self.get_assignments()
        #     
        return initial_boxes

    def get_assignments(self):
        print("[+] Getting assignment content now")
        pass

    def start(self):
        """Navigates to the courses dashboard and validates state."""
        self.load_driver("login")
        self.driver.get(self.url)
        self.wait_until_page_loaded()

        try:
            WebDriverWait(self.driver, 10).until(EC.url_contains("/ultra/course"))
            print(f"[+] Driver successfully reached {self.driver.current_url}")
        except TimeoutException:
            print("[-] Not authenticated. Initiating manual login...")
            self.close()
            self.login()
            self.start()
            return

        courses = self.get_courses()
        
        print(f"[+] Found {len(courses)} courses:")
        for name, elem in courses.items():
            print(f"  - {name}")


        finished_courses = []
        print(f"[+] ----------------------------")

        input()
        while len(finished_courses) < len(courses):
        # while len(finished_courses) < 1:
        
            for k, v in courses.items():
                if k not in finished_courses:
                    # if k.strip() == "COMP 390-004 Software Engineering F26":
                    print(f"[+] Clicking {k} now.")
                    course = v
                    course_name = k
                    course.click()

                    try:
                        WebDriverWait(self.driver, 10).until(EC.url_contains("/ultra/courses/_"))
                    except Exception:
                        print(f"[-] Could not get new course {course_name}")
                        self.close()
                        return
                    else:

                        
                        # TODO: fix and make content actually have a dictionary bitch
                        content = self.get_content(course_name)

                        
                        print("\n\n-----------------------------------------------------\n\n")
                        print(f"\n[+] Total items found for {course_name}: {len(content)}")
                        for content_path in self.results.keys():
                            print(f"[+] {content_path}")
                        print("\n\n-----------------------------------------------------\n\n")
                        self.download_manager.set_root(self.driver, f"{DOWNLOAD_DIR}")
                        time.sleep(2)

                    finished_courses.append(course_name)
                    self.wrapped_elements = {}
                    self.assignments = {}
                    self.resources = {}
                    print(f"[+] finished course {course_name}")
                    break


            
            self.driver.get(self.url)
        # self.driver.get(self.url)
            self.wait_until_page_loaded()
            try:
                WebDriverWait(self.driver, 10).until(EC.url_contains("/ultra/course"))
                print(f"[+] Driver successfully reached {self.driver.current_url}")
            except TimeoutException:
                print("[-] ERROR -  Couldnt go back to origin page!!!")
                return

            else:
                print("[+] Getting courses")
                courses = self.get_courses()
            # break

    # ---------------------------------------------------------
    # Teardown
    # ---------------------------------------------------------

    def close(self):
        if self.driver:
            try:
                print("[*] Quitting driver...")
                self.driver.quit()
            except Exception:
                pass
            finally:
                self.driver = None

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
