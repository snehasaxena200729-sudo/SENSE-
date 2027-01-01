"""The name of a person, as it was most likely said.

Speech recognition writes down ordinary English words for many Indian names: "This is Vansh" comes back
as "this is one" or "this is bunch". Such a word is never saved by itself. It is compared by SOUND with a list of
names, and the user is asked: "Did you say Vansh?"

    resolve("sneha")  -> ("Sneha", [])                on the list: no question
    resolve("bunch")  -> (None, ["Vansh", ..., "Bunch"])    what to ask, in this order

Everything works offline. To add a name, write it into NAMES.
"""
import re

# The family words first, then given names, common ones first. One spelling of each name is enough: "Puja" is found too.
NAMES = """
Mummy Mumma Mom Mama Papa Dad Daddy Baba Amma Appa Ammi Abbu Maa Dada Dadi Nana Nani Didi Bhaiya Bhabhi Chacha Chachi
Mother Father Brother Sister Husband Wife Mami Masi Mausi Mausa Bua Fufa Tau Tai Jiju Jija Beta Beti Uncle Aunty Grandma Grandpa Thatha Paati Ajji Anna Akka
Aai Aaji Ajoba Kaka Kaki Kaku Dida Thakuma Dadu Nanu Dadaji Dadiji Nanaji Naniji Mataji Pitaji Guruji

Aarav Vansh Vihaan Aditya Arjun Sneha Priya Ananya Rohan Rahul Neha Pooja Riya Aryan Ansh Krish Yash Dev Ishaan Kabir
Kavya Diya Anjali Divya Nisha Shreya Isha Aisha Simran Meera Kiran Amit Ankit Sumit Rohit Mohit Nitin Sachin Vivek
Vikas Vikram Varun Tarun Arun Karan Kunal Gaurav Saurabh Harsh Jay Om Shiv Ram Krishna Gopal Mohan Sohan Suresh Ramesh
Mahesh Rajesh Mukesh Dinesh Naresh Ganesh Umesh Kamlesh Lokesh Rakesh Yogesh Hitesh Jitesh Nilesh Ritesh Hritesh Brijesh
Girish Harish Satish Manish Ashish Anish Danish Sanjay Ajay Vijay Abhay Akshay Uday Vinay Tanmay Chinmay Sanjeev Rajeev
Sandeep Pradeep Kuldeep Deepak Jaideep Navdeep Amandeep Hardeep Mandeep Gurpreet Harpreet Manpreet Jaspreet Navpreet
Sunita Anita Kavita Savita Babita Lalita Namita Sangeeta Geeta Seeta Rita Neeta Smita Mamta Shweta Ankita Nikita Sushmita
Rekha Surekha Sulekha Lekha Radha Sudha Vasudha Megha Usha Asha Alisha Manisha Tanisha Anusha Natasha Varsha Harsha
Lakshmi Saraswati Parvati Durga Kali Ganga Yamuna Gayatri Savitri Sumitra Kamala Vimala Nirmala Sheela Leela Urmila
Sharmila Shakuntala Kaushalya Sushila Pushpa Rajni Ragini Padmini Nandini Kamini Yamini Damini Roshni Ashwini
Shalini Malini Mohini Rohini Sohini Kalyani Bhavani Shivani Himani Janaki Rukmini Devaki Vaishnavi Pallavi Madhavi
Tanvi Anvi Janhvi Manvi Saanvi Vaani Rani Avni Dhwani Shraddha Nidhi Siddhi Riddhi Aarti Bharti Swati Jyoti Preeti
Kirti Stuti Shruti Smriti Aditi Kriti Maitri Gargi Trisha Prisha Disha Drisha Myra Kiara Tara Zara Sara Ira Aara Anaya
Inaya Aanya Tanya Sanya Saumya Ramya Kamya Navya Bhavya Kavita Aadhya Aaradhya Vidya Sandhya Vandana Archana Sadhana
Aradhana Kalpana Alpana Ranjana Sanjana Anjana Bhavna Sapna Rachna Prerna Karishma Reshma Seema Neelima Garima Mahima
Purnima Uma Rama Hema Prema Shobha Abha Prabha Pratibha Sulbha Veena Meena Reena Leena Teena Hina Karina Zarina
Rubina Madhuri Mayuri Kasturi Gauri Chitra Mitra Sumedha Medha Snigdha Mugdha Anuradha Yashoda Sharda Nanda Nalini
Kumud Kusum Poonam Sonam Neelam Shabnam Komal Kajal Payal Sonal Hiral Heena Sonali Rupali Dipali Vaishali Mitali
Gitali Anjali Chanchal Muskan Khushi Khushboo Jasmine Juhi Ruhi Mahi Maahi Pari Gudiya Pinky Rinku Chinki Sweety Dolly
Bobby Lucky Sunny Vicky Ricky Monu Sonu Golu Chotu Guddu Pappu Raju Bablu Bunty Tinku Pintu Chintu Mintu Rinki Mini Mona
Sona Soni Moni Nikki Vicki Babli Bubbly Honey Shalu Shilpa Shipra Kshama Ruchi Suchi Prachi Rashi Sakshi Meenakshi
Kamakshi Tanushree Jayshree Bhagyashree Rajshree Vishakha Shikha Anamika Radhika Bhumika Kritika Kartika Ambika Devika
Malvika Vedika Yuvika Advika Ritika Nitika Mallika Monika Sonika Deepika Gopika Chandrika Niharika Sagarika Lavanya
Kanika Anika Manika Tarika Sarika Ishika Anshika Vanshika Mansi Tulsi Urvashi Kashi Ayushi Mahek Mehak Palak Falak
Jhanvi Jiya Siya Tiya Miya Dia Piya Priyanka Alka Malika Sanskriti Prakriti Akriti Jagriti Aakansha Himanshi
Divyanshi Priyanshi Deepanshi Shivanshi Vanshi Anshu Himanshu Sudhanshu Divyanshu Priyanshu Deepanshu Shivansh Devansh
Reyansh Divyansh Ekansh Vedansh Suryansh Daksh Laksh Lakshya Naksh Moksh Raksh Parth Siddharth Samarth Atharva
Atharv Arnav Pranav Raghav Madhav Keshav Vaibhav Abhinav Manav Advait Aarush Ayush Piyush Pratyush Ankush Aayansh Ayaan
Armaan Aman Raman Chaman Naman Shaan Kiaan Rihaan Rehan Farhan Zeeshan Salman Imran Irfan Usman Rizwan Arsalan Ahaan
Vivaan Jeevan Pawan Chetan Ketan Ratan Nathan Manthan Kishan Kishore Nandkishore Roshan Darshan Sudarshan Bhushan Lakhan
Madan Sajjan Rajan Ranjan Niranjan Nishant Prashant Sushant Hemant Vasant Anant Jayant Srikant Rajnikant Shashikant
Abhishek Kartik Hardik Ritwik Satvik Advik Ruhaan Hrithik Kaushik Pratik Prateek Shashank Mayank Priyank Divyank
Vishal Kushal Nihal Iqbal Jamal Kamal Nirmal Vimal Bimal Amol Anmol Rahil Sahil Nikhil Akhil Anil Sunil Kapil Suneel Ashok
Alok Vinod Pramod Manoj Saroj Pankaj Neeraj Dheeraj Suraj Viraj Aaraj Ojas Tejas Shreyas Vishwas Kailash Prakash Akash
Avinash Subhash Santosh Paritosh Ashutosh Rajat Bharat Virat Ranjeet Ajit Amrit Sumeet Manmeet Jasmeet Harmeet Jeet
Sukhdev Baldev Vasudev Mahadev Jagdev Gurdev Kapildev Dhruv Vishnu Brahma Shankar Shekhar Chandrashekhar Sagar Sudhakar
Prabhakar Diwakar Dinkar Onkar Omkar Tushar Kumar Akbar Samar Amar Kuber Veer Ranveer Ranbir Mahaveer Balveer Sudhir
Sameer Tanveer Zaheer Kabeer Raghuveer Sukhbir Jasbir Dharmendra Rajendra Mahendra Surendra Narendra Virendra Devendra
Jitendra Upendra Satyendra Yogendra Bhupendra Jogindar Joginder Surinder Ravinder Satinder Rupinder Harinder
Ravi Hari Murli Banwari Girdhari Bihari Tiwari Rishi Shashi Kashish Bhuvan Shravan Shlok Yug Yuvraj Prithviraj
Jairaj Hansraj Devraj Nagaraj Siddhant Vedant Ved Vidit Lalit Rohit Udit Mudit Rachit Sanchit Harshit Lakshit Archit
Ankur Mayur Shakti Bhakti Mukti Trupti Tripti Deepti Gupta Aniket Saket Sanket Samir Aamir Nazir Bashir Javed Naved
Saif Arif Asif Kashif Yusuf Yunus Imtiaz Firoz Feroz Parvez Shahid Khalid Wahid Majid Sajid Rashid Hamid Junaid Zaid
Ahmed Mohammed Mahmud Ali Hasan Hussain Abdul Karim Rahim Salim Nadeem Faheem Ibrahim Ismail Yakub Ayub Shoaib Sohail
Faisal Bilal Hilal Zainab Fatima Ayesha Khadija Maryam Mariam Salma Najma Shabana Farzana Rukhsana Rehana Sultana
Parveen Nasreen Yasmin Nazneen Noor Sana Hiba Zoya Rabia Saba Farah Nargis Mumtaz Shaheen Afreen Alia Ruksar
Murugan Senthil Selvam Kumaran Karthik Balaji Venkatesh Venkat Srinivas Raghu Raghuram Sriram Jayaram Sitaram Balaram
Subramaniam Natarajan Nagarajan Soundarya Aishwarya Dhanush Surya Ajith Vignesh Dinakaran Prabhu Arvind Aravind Govind
Mukund Milind Anand Sadanand Vivekanand Shanti Shantanu Atanu Abhijeet Satyajit Indrajeet Sourav Shubham Shubhankar
Anirudh Anirban Arnab Arijit Debashish Tapas Tapan Swapan Subrata Sukanta Sukumar Partha Dipankar Dipen Jiten Hiren
Biren Bhargav Bhavesh Bhavin Chirag Darshana Dhaval Dhara Falguni Hetal Jignesh Ketul Mehul Mihir Mitul Nirav Parag
Paresh Pinal Rutvik Rushil Ronak Rakshit Smit Tejal Urvi Viral Vipul Zeel Aniruddha Sachi Mukta Mrunal Mrinal Mrunalini
Tukaram Sayali Sai Saee Saili Shivaji Sambhaji Pandurang Vitthal Gajanan Hrishikesh Rugved Soham Ayur Swara Sharvari
Shravani Shreyasi Shrestha Samaira Amaira Aahana Ahana Ishani Ishita Ishaani Avantika Aaliya Anushka Kangana Katrina
Kareena Kriti Shilpi Preity Juhi Kajol Rani Tabu Nora Navneet Nimrat Nirmal Parminder Pritam Sukhwinder Tejinder Balwinder
Gurleen Harleen Jasleen Mehar Mehr Avleen Gurnoor Sehaj Angad Fateh Joban Zorawar Arshdeep Jagdish Jagjit Daljeet
Kuljeet Charanjeet Paramjeet Sarabjit Balbir Nav Navin Naveen Praveen Pravin Jatin Yatin Matin Vipin Bipin Kavin
Ashwin Kevin Melvin Alvin John Joseph Thomas Mathew George Jacob Peter Paul David Daniel Samuel Anthony Maria Mary
Jessica Jennifer Elizabeth Susan Sarah Anna Annie Nancy Rosy Rose Julie Sheeba Shiny Bindu Sindhu Indu Madhu Manju Anju
Sanju Ranju Renu Meenu Neenu Minu Tinu Anu Tanu Manu Sonu Nitu Ritu Jitu Mithu Babu Shambhu Bholu Raj Viraj Taj Hans
Hansa Hansika Hamsa Tejaswini Tejaswi Yashaswini Yashasvi Yashvi Yamini Dhanya Sowmya Remya Athira Aswathy Nithya
Nithin Sreeja Sreelakshmi Sruthi Keerthi Thara Revathi Rohith Abhilash Abhiram Abhimanyu Agastya Akhilesh Amulya Anagha
Anoop Anup Anupam Anupama Apoorva Apurva Arpit Arpita Atul Avinash Ayan Bela Bina Chandan Chandni Chandra Charu Charvi
Chaitanya Chaitali Daya Deepa Deepti Devi Dhairya Dhanraj Dhananjay Dhriti Dipika Ekta Esha Gagan Gautam Gautami
Geetanjali Gitanjali Guneet Hemlata Hemangi Himesh Inder Indira Indrani Jagannath Jaya Jayanti Jivika Kalindi Kanchan
Kanha Karuna Kashvi Kaveri Ketaki Kishori Kokila Lata Latika Lav Kush Lina Luv Madhur Mahi Mandira Mangal Manan Mayank
Maya Mridul Mridula Mukul Nakul Namrata Narayan Navya Neel Neelesh Netra Nimisha Nirupama Nishita Nishtha Nitya Nivedita
Nupur Oviya Padma Pakhi Pallav Parul Pihu Pragati Pragya Pranay Pranjal Pratap Pratiksha Priyansh Punit Puneet Purvi
Rachana Raksha Ram Ramakant Ranvir Rashmi Ravina Richa Rishabh Ritesh Rohan Ruchika Rudra Rupa Rupesh Sadhna Sahana
Samiksha Sanchita Sanjivani Sapan Sarang Sarita Sarthak Satya Shalaka Sharad Sharmishtha Sheetal Shefali Shivam Shourya
Shubhangi Shubhi Shyam Ghanshyam Sonakshi Sonia Srishti Subodh Suhana Suhani Suman Sumati Supriya Surabhi Sushma Swapnil
Swarnima Tanay Tapasya Tejaswi Trilok Tripta Tushita Ujjwal Ujwala Unnati Upasana Utkarsh Uttam Vaidehi Vanya Vasudha
Vinita Vipasha Viren Vrinda Vyom Yashika Yashpal Yuvan Zubin Nav Krrish Lavish Aksh Akshat Akshara Akshita Aashi Aadi
Aarna Aarohi Aahan Arham Arya Ariana Atreyi Avyaan Bani Chavi Dhyan Eva Evaan Gunjan Hridaan Hriday Ivaan Ivan Kaira
Kavin Kian Krisha Mishka Mishti Misha Nirvaan Nyra Pranavi Praneel Rian Ridhima Rudransh Rumi Saisha Samar Sharvil
Shanaya Shaurya Tanush Tvisha Viaan Vihana Yuvaan Zain
""".split()

# English words that don't sound the way they are written
_SAID = {"one": "van", "won": "van", "once": "vans", "ones": "vans", "wants": "vans", "hour": "aur", "eye": "ai", "i": "ai",
         "you": "yu", "two": "tu", "eight": "et", "of": "av", "a": "e", "the": "da", "why": "vai", "know": "no",
         "daughter": "dotar", "mumbai": "mumbai", "there": "der", "their": "der", "home": "hom", "due": "du",
         "some": "sam", "come": "kam", "love": "lav", "sonny": "sani", "roof": "ruf"}
_LETTERS = [("tch", "C"), ("chh", "C"), ("ch", "C"), ("ksh", "kS"), ("sch", "S"), ("sh", "S"), ("ph", "f"), ("th", "t"),
            ("dh", "d"), ("bh", "b"), ("gh", "g"), ("kh", "k"), ("jh", "j"), ("wh", "v"), ("ck", "k"), ("x", "ks"),
            ("q", "k"), ("w", "v"), ("z", "j"), ("ce", "se"), ("ci", "si"), ("c", "k"), ("oo", "u"), ("ou", "u"),
            ("ee", "i"), ("ea", "i"), ("ai", "e"), ("ay", "e"), ("ei", "e"), ("ey", "e"), ("au", "o"), ("aw", "o"),
            ("y", "i")]
_VOWELS = set("aeiou")
_NEAR = [set("bvpf"), set("mn"), set("sSCj"), set("tdr"), set("kg"), set("lr"), set("mb"), set("nl")]
# the same sound, but two different people: always ask
_TWO_PEOPLE = {"dadi"}

CLOSE = 0.55               # less alike than this is not worth a question
ASK = 2                    # names from the list that are asked about, before what was heard itself

YES = {"yes", "yeah", "yep", "yup", "correct", "right", "haan", "han", "haa", "ha", "ji", "sahi", "theek", "हाँ", "हां", "हा",
       "जी", "सही", "ठीक"}
NO = {"no", "nope", "nah", "not", "wrong", "nahi", "nahin", "nai", "galat", "नहीं", "नही", "ना", "गलत"}
CANCEL = {"cancel", "stop", "leave", "forget", "rehne", "रहने", "छोड़ो"}
_AROUND = {"it", "is", "its", "it's", "this", "that", "i", "said", "say", "the", "name", "a", "an", "my", "hai", "है", "please",
           "person", "sir", "madam"}


def sound(word):
    """How a word sounds, one letter for each sound: 'Pooja' and 'Puja' -> 'puja'."""
    w = re.sub(r"[^a-z]", "", word.lower())
    w = _SAID.get(w, w)
    if len(w) > 3 and w.endswith("e") and w[-2] not in _VOWELS:
        w = w[:-1]                                        # the silent e of English
    for letters, one in _LETTERS:
        w = w.replace(letters, one)
    return re.sub(r"(.)\1+", r"\1", w)


def _swap(a, b):
    if a == b:
        return 0.0
    if a in _VOWELS and b in _VOWELS:
        return 0.35
    if any(a in near and b in near for near in _NEAR):
        return 0.45
    return 1.0


def _lost(ch, place, length):
    """What it costs that a sound was not heard. A soft sound at the end is lost easily: Van(sh)."""
    if ch == "h":
        return 0.3
    if ch in _VOWELS:
        return 0.55 if place in (0, length - 1) else 0.4
    return 0.45 if place == length - 1 else 0.8


def alike(a, b):
    """0 to 1: how much two words sound the same. Both as sound() gives them."""
    if not a or not b:
        return 0.0
    row = [0.0]
    for j, ch in enumerate(b):
        row.append(row[-1] + _lost(ch, j, len(b)))
    for i, x in enumerate(a):
        new = [row[0] + _lost(x, i, len(a))]
        for j, y in enumerate(b):
            new.append(min(row[j] + _swap(x, y), row[j + 1] + _lost(x, i, len(a)), new[j] + _lost(y, j, len(b))))
        row = new
    return max(0.0, 1.0 - row[-1] / max(len(a), len(b)))


_written, _by_sound = {}, {}
for _n in NAMES:
    _written.setdefault(_n.lower(), _n)
    _by_sound.setdefault(sound(_n), _n)


_FAMILY = {n.lower() for n in NAMES[:NAMES.index("Aarav")]}


def is_family(words):
    """["mummy"] or ["brother"]: "this is my mummy" is a person, "this is my cup" is a thing."""
    return bool(words) and words[0] in _FAMILY


def _words(heard):
    words = re.sub(r"[^a-z' ]", " ", heard.lower()).split()
    while len(words) > 1 and words[0] in ("a", "an", "the", "my", "our"):
        words = words[1:]
    return words


def listed(heard, known=()):
    """The name as it is written, when what was heard is surely one on the list or somebody SENSE knows."""
    words = _words(heard)
    if not words or len(words) > 3:
        return None
    full = " ".join(words)
    for name in known:
        if name.lower() not in _SAID and name.lower() == full:
            return name
    first, rest = words[0], words[1:]
    if sound(first) in _TWO_PEOPLE:
        return None
    if first in _SAID:                                    # an English word, whatever it sounds like
        return None
    name = _written.get(first) or _by_sound.get(sound(first))
    if name is None or any(w in _AROUND or len(w) < 3 for w in rest):
        return None
    return " ".join([name] + [w.capitalize() for w in rest])


def candidates(hearings, known=(), refused=()):
    """Names that sound like what was heard, the most likely first. hearings: every try of the same name."""
    sounds = [sound("".join(_words(h))) for h in hearings]
    sounds = [s for s in sounds if s]
    no = {r.lower() for r in refused}
    scored, seen = [], set()
    for place, name in enumerate(list(known) + NAMES):
        low = name.lower()
        if low in no or low in _SAID or low in seen or not sounds:
            continue
        seen.add(low)
        mine = sound(name)
        score = sum(alike(s, mine) for s in sounds) / len(sounds)
        if score >= CLOSE:
            scored.append((-score + min(place, 400) * 0.0001, name))         # equally alike: the more common name
    return [name for _, name in sorted(scored)]


def resolve(heard, known=(), earlier=(), refused=()):
    """(name, []) when it is sure, else (None, names to ask about). Nothing to ask: (None, [])."""
    words = _words(heard)
    if not words:
        return None, []
    sure = listed(heard, known)
    if sure and sure.lower() not in {r.lower() for r in refused}:
        return sure, []
    ask = candidates([*earlier, heard], known, refused)[:ASK]
    itself = " ".join(words).title()
    if len(words) <= 3 and len(itself) > 1 and itself.lower() not in {r.lower() for r in refused} | {a.lower() for a in ask} \
            and not any(w in _SAID for w in words):
        ask.append(itself)
    return None, ask


def from_hindi(roman):
    """A name written in Hindi letters and spelt out ('vansh') -> as it is on the list, or None."""
    sure = listed(roman)
    if sure:
        return sure.lower()
    best = candidates([roman])[:1]
    return best[0].lower() if best and alike(sound(roman), sound(best[0])) >= 0.8 else None


class NameCheck:
    """The question "Did you say Vansh?" and its answer."""
    WAIT_S = 45.0

    def __init__(self):
        self.clear()

    def clear(self):
        self.heard, self.refused, self.ask, self.until = [], [], [], 0.0

    def waiting(self, now):
        return bool(self.ask) and now < self.until

    def _again(self):
        """The list is through: the next try of the name still counts together with this one."""
        self.ask = []
        return None, ("Sorry, I did not get the name. Please say: this is, and then the name, slowly. "
                      "The name can also be typed on the guardian page.")

    def _question(self, now):
        self.until = now + self.WAIT_S
        return None, f"Did you say {self.ask[0]}? Say yes or no."

    def introduce(self, heard, now, known=()):
        """'this is <heard>' -> (name to learn, None) or (None, what to ask)."""
        if now >= self.until:
            self.clear()
        name, ask = resolve(heard, known, self.heard, self.refused)
        if name:
            self.clear()
            return name, None
        self.heard.append(heard)
        self.until = now + self.WAIT_S
        self.ask = ask
        return self._question(now) if ask else self._again()

    def answer(self, text, now, known=()):
        """What the user says while a question is open -> (name, None), (None, reply), or None: it was something else."""
        if not self.waiting(now):
            return None
        words = [w for w in re.split(r"[\s,.!?।]+", text.lower()) if w]
        left = [w for w in words if w not in YES | NO | _AROUND]
        yes, no = any(w in YES for w in words), any(w in NO for w in words)
        if words and words[0] in CANCEL and len(words) <= 3:
            self.clear()
            return None, "Okay. I did not save anyone."
        if yes and not no and (not left or " ".join(left) == self.ask[0].lower()):
            name = self.ask[0]
            self.clear()
            return name, None
        if no:
            self.refused.append(self.ask.pop(0))
            if left and len(left) <= 2:                   # "no, Vansh"
                return self.introduce(" ".join(left), now, known)
            if left:
                self.clear()
                return None
            return self._question(now) if self.ask else self._again()
        if len(left) == 1 and len(words) <= 3:            # only the name, once more
            word = left[0]
            if word == self.ask[0].lower() or listed(word, known):
                return self.introduce(word, now, known)
        self.ask = []                                     # another command: the question is dropped
        return None
