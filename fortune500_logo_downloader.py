"""
fortune500_logo_downloader.py
─────────────────────────────────────────────────────────────────────────────
Bulk-downloads logos for all Fortune 500 companies.

Priority chain (fastest / most accurate first):
  1. Clearbit Logo API  → https://logo.clearbit.com/{domain}
  2. Clearbit slug      → https://logo.clearbit.com/{slug}.com
  3. Wikipedia REST     → thumbnail from summary endpoint
  4. DuckDuckGo images  → "{company} logo transparent"

Only images that pass the logo-heuristic validator are saved.

Usage
-----
  python fortune500_logo_downloader.py              # download all missing
  python fortune500_logo_downloader.py --resume     # skip already-downloaded
  python fortune500_logo_downloader.py --workers 20 # override thread count
  python fortune500_logo_downloader.py --out path/  # custom output folder
"""

import os
import re
import sys
import time
import argparse
import io
import concurrent.futures
from pathlib import Path

import requests
from PIL import Image

# ─── Config ──────────────────────────────────────────────────────────────────

DEFAULT_OUT    = os.path.join(os.path.dirname(__file__), "datasets", "fortune500_logos")
DEFAULT_WORKERS = 10
DELAY_BETWEEN   = 0.15   # seconds per request (polite rate limiting)
TIMEOUT         = 10
HEADERS         = {"User-Agent": "Fortune500LogoBot/1.0 (educational research project)"}

# ─── Fortune 500 Company → Domain Map ────────────────────────────────────────
# Format: ("Company Name", "domain.com")
# Covers the Fortune 500 list (2023-2024 edition)

FORTUNE_500 = [
    # Rank 1-50
    ("Walmart",                     "walmart.com"),
    ("Amazon",                      "amazon.com"),
    ("ExxonMobil",                  "exxonmobil.com"),
    ("Apple",                       "apple.com"),
    ("UnitedHealth Group",          "unitedhealthgroup.com"),
    ("CVS Health",                  "cvshealth.com"),
    ("Berkshire Hathaway",          "berkshirehathaway.com"),
    ("Alphabet",                    "abc.xyz"),
    ("McKesson",                    "mckesson.com"),
    ("Amerisource Bergen",          "amerisourcebergen.com"),
    ("Cigna",                       "cigna.com"),
    ("AT&T",                        "att.com"),
    ("Microsoft",                   "microsoft.com"),
    ("Cardinal Health",             "cardinalhealth.com"),
    ("Chevron",                     "chevron.com"),
    ("Home Depot",                  "homedepot.com"),
    ("Costco",                      "costco.com"),
    ("Walgreens Boots Alliance",    "walgreens.com"),
    ("Marathon Petroleum",          "marathonpetroleum.com"),
    ("Elevance Health",             "elevancehealth.com"),
    ("Kroger",                      "kroger.com"),
    ("Ford Motor",                  "ford.com"),
    ("Valero Energy",               "valero.com"),
    ("JPMorgan Chase",              "jpmorganchase.com"),
    ("General Motors",              "gm.com"),
    ("Centene",                     "centene.com"),
    ("Meta Platforms",              "meta.com"),
    ("Comcast",                     "comcast.com"),
    ("Phillips 66",                 "phillips66.com"),
    ("Fannie Mae",                  "fanniemae.com"),
    ("Dell Technologies",           "dell.com"),
    ("Target",                      "target.com"),
    ("United Parcel Service",       "ups.com"),
    ("Lowe's",                      "lowes.com"),
    ("Bank of America",             "bankofamerica.com"),
    ("Johnson & Johnson",           "jnj.com"),
    ("Archer Daniels Midland",      "adm.com"),
    ("Wells Fargo",                 "wellsfargo.com"),
    ("Tesla",                       "tesla.com"),
    ("Humana",                      "humana.com"),
    ("State Farm Insurance",        "statefarm.com"),
    ("Pfizer",                      "pfizer.com"),
    ("Citigroup",                   "citi.com"),
    ("PepsiCo",                     "pepsico.com"),
    ("Intel",                       "intel.com"),
    ("Prudential Financial",        "prudential.com"),
    ("Albertsons",                  "albertsons.com"),
    ("Sysco",                       "sysco.com"),
    ("Lockheed Martin",             "lockheedmartin.com"),
    ("FedEx",                       "fedex.com"),
    # Rank 51-100
    ("Anthem",                      "anthem.com"),
    ("HCA Healthcare",              "hcahealthcare.com"),
    ("Boeing",                      "boeing.com"),
    ("Freddie Mac",                 "freddiemac.com"),
    ("Goldman Sachs Group",         "goldmansachs.com"),
    ("Raytheon Technologies",       "rtx.com"),
    ("Morgan Stanley",              "morganstanley.com"),
    ("Charter Communications",      "charter.com"),
    ("Procter & Gamble",            "pg.com"),
    ("General Electric",            "ge.com"),
    ("Energy Transfer",             "energytransfer.com"),
    ("Nationwide",                  "nationwide.com"),
    ("Deere & Company",             "deere.com"),
    ("Abbott Laboratories",         "abbott.com"),
    ("TIAA",                        "tiaa.org"),
    ("American Express",            "americanexpress.com"),
    ("MetLife",                     "metlife.com"),
    ("Walt Disney",                 "thewaltdisneycompany.com"),
    ("AbbVie",                      "abbvie.com"),
    ("Tyson Foods",                 "tysonfoods.com"),
    ("United Airlines Holdings",    "united.com"),
    ("Caterpillar",                 "caterpillar.com"),
    ("Aetna",                       "aetna.com"),
    ("Cencora",                     "cencora.com"),
    ("Merck",                       "merck.com"),
    ("Allstate",                    "allstate.com"),
    ("New York Life Insurance",     "newyorklife.com"),
    ("Coca-Cola",                   "coca-cola.com"),
    ("ConocoPhillips",              "conocophillips.com"),
    ("Best Buy",                    "bestbuy.com"),
    ("Gilead Sciences",             "gilead.com"),
    ("Publix Super Markets",        "publix.com"),
    ("Microsoft",                   "microsoft.com"),
    ("Nike",                        "nike.com"),
    ("Blackstone Group",            "blackstone.com"),
    ("Accenture",                   "accenture.com"),
    ("Oracle",                      "oracle.com"),
    ("American International Group","aig.com"),
    ("Bristol Myers Squibb",        "bms.com"),
    ("Delta Air Lines",             "delta.com"),
    ("Northrop Grumman",            "northropgrumman.com"),
    ("International Business Machines","ibm.com"),
    ("Thermo Fisher Scientific",    "thermofisher.com"),
    ("Dow",                         "dow.com"),
    ("Honeywell International",     "honeywell.com"),
    ("Exelon",                      "exeloncorp.com"),
    ("3M",                          "3m.com"),
    ("PayPal Holdings",             "paypal.com"),
    ("Verizon Communications",      "verizon.com"),
    ("Freeport-McMoRan",            "fcx.com"),
    # Rank 101-150
    ("Anthem",                      "anthem.com"),
    ("Archer Daniels Midland",      "adm.com"),
    ("AutoNation",                  "autonation.com"),
    ("Arrow Electronics",           "arrow.com"),
    ("Avnet",                       "avnet.com"),
    ("Baker Hughes",                "bakerhughes.com"),
    ("Ball Corporation",            "ball.com"),
    ("Baxter International",        "baxter.com"),
    ("Biogen",                      "biogen.com"),
    ("Booking Holdings",            "bookingholdings.com"),
    ("Brown-Forman",                "brown-forman.com"),
    ("C.H. Robinson",               "chrobinson.com"),
    ("Capital One Financial",       "capitalone.com"),
    ("Cargill",                     "cargill.com"),
    ("Celanese",                    "celanese.com"),
    ("CenterPoint Energy",          "centerpointenergy.com"),
    ("Cisco Systems",               "cisco.com"),
    ("Colgate-Palmolive",           "colgate.com"),
    ("CMS Energy",                  "cmsenergy.com"),
    ("CNA Financial",               "cna.com"),
    ("Consolidated Edison",         "coned.com"),
    ("CSX",                         "csx.com"),
    ("Cummins",                     "cummins.com"),
    ("D.R. Horton",                 "drhorton.com"),
    ("Danaher",                     "danaher.com"),
    ("Darden Restaurants",          "darden.com"),
    ("DTE Energy",                  "dteenergy.com"),
    ("DuPont de Nemours",           "dupont.com"),
    ("Eastman Chemical",            "eastman.com"),
    ("Edison International",        "edisonintl.com"),
    ("Eli Lilly",                   "lilly.com"),
    ("Enterprise Products Partners","enterpriseproducts.com"),
    ("Estée Lauder",                "elcompanies.com"),
    ("Fidelity National Financial", "fnf.com"),
    ("FirstEnergy",                 "firstenergycorp.com"),
    ("Fluor",                       "fluor.com"),
    ("Genuine Parts",               "genuineparts.com"),
    ("Global Payments",             "globalpayments.com"),
    ("Halliburton",                 "halliburton.com"),
    ("Harley-Davidson",             "harley-davidson.com"),
    ("Hartford Financial Services", "thehartford.com"),
    ("HollyFrontier",               "hollyfrontier.com"),
    ("HP",                          "hp.com"),
    ("Huntington Bancshares",       "huntington.com"),
    ("Ingram Micro",                "ingrammicro.com"),
    ("International Paper",         "internationalpaper.com"),
    ("Interpublic Group",           "interpublic.com"),
    ("Johnson Controls International","johnsoncontrols.com"),
    ("Kellogg",                     "kelloggs.com"),
    ("KeyCorp",                     "key.com"),
    # Rank 151-200
    ("Kimberly-Clark",              "kimberly-clark.com"),
    ("Kraft Heinz",                 "kraftheinzcompany.com"),
    ("L Brands",                    "lb.com"),
    ("Leidos Holdings",             "leidos.com"),
    ("Lennar",                      "lennar.com"),
    ("Lincoln National",            "lfg.com"),
    ("Marriott International",      "marriott.com"),
    ("Marsh McLennan",              "mmc.com"),
    ("MassMutual",                  "massmutual.com"),
    ("Mastercard",                  "mastercard.com"),
    ("McCormick & Company",         "mccormick.com"),
    ("McDonald's",                  "mcdonalds.com"),
    ("MGM Resorts International",   "mgmresorts.com"),
    ("Molina Healthcare",           "molinahealthcare.com"),
    ("Mondelez International",      "mondelezinternational.com"),
    ("Nucor",                       "nucor.com"),
    ("Nvidia",                      "nvidia.com"),
    ("O'Reilly Automotive",         "oreillyauto.com"),
    ("Olin",                        "olin.com"),
    ("Omnicom Group",               "omnicomgroup.com"),
    ("ONEOK",                       "oneok.com"),
    ("Oshkosh",                     "oshkoshcorp.com"),
    ("Owens & Minor",               "owens-minor.com"),
    ("Parker Hannifin",             "parker.com"),
    ("Penske Automotive Group",     "penskecars.com"),
    ("Pfizer",                      "pfizer.com"),
    ("Plains GP Holdings",          "plainsallamerican.com"),
    ("PPG Industries",              "ppg.com"),
    ("Principal Financial Group",   "principal.com"),
    ("Progressive",                 "progressive.com"),
    ("Quanta Services",             "quantaservices.com"),
    ("Ralph Lauren",                "ralphlauren.com"),
    ("Raymond James Financial",     "raymondjames.com"),
    ("Realogy Holdings",            "realogy.com"),
    ("Regions Financial",           "regions.com"),
    ("Robert Half International",   "roberthalf.com"),
    ("Rockwell Automation",         "rockwellautomation.com"),
    ("Roper Technologies",          "ropertech.com"),
    ("Ross Stores",                 "rossstores.com"),
    ("Salesforce",                  "salesforce.com"),
    ("Sanmina",                     "sanmina.com"),
    ("Sara Lee",                    "sara-lee.com"),
    ("Schlumberger",                "slb.com"),
    ("Seagate Technology",          "seagate.com"),
    ("ServiceNow",                  "servicenow.com"),
    ("Sherwin-Williams",            "sherwin-williams.com"),
    ("Simon Property Group",        "simon.com"),
    ("Snap-on",                     "snapon.com"),
    ("Southern Company",            "southerncompany.com"),
    ("Spirit AeroSystems",          "spiritaero.com"),
    # Rank 201-250
    ("SS&C Technologies",           "ssctech.com"),
    ("Starbucks",                   "starbucks.com"),
    ("State Street",                "statestreet.com"),
    ("Steel Technologies",          "steeltechnologies.com"),
    ("Synchrony Financial",         "synchrony.com"),
    ("T-Mobile US",                 "t-mobile.com"),
    ("Tenet Healthcare",            "tenethealth.com"),
    ("Textron",                     "textron.com"),
    ("TJX Companies",               "tjx.com"),
    ("Toll Brothers",               "tollbrothers.com"),
    ("Trane Technologies",          "tranetechnologies.com"),
    ("Travelers Companies",         "travelers.com"),
    ("Truist Financial",            "truist.com"),
    ("Twitter",                     "twitter.com"),
    ("Tyson Foods",                 "tysonfoods.com"),
    ("Unum Group",                  "unum.com"),
    ("US Bancorp",                  "usbank.com"),
    ("US Foods Holding",            "usfoods.com"),
    ("USAA",                        "usaa.com"),
    ("Uber Technologies",           "uber.com"),
    ("VF Corporation",              "vfc.com"),
    ("Viacom",                      "viacomcbs.com"),
    ("Vistra",                      "vistracorp.com"),
    ("Waste Management",            "wm.com"),
    ("WEC Energy Group",            "wecenergygroup.com"),
    ("Western Digital",             "westerndigital.com"),
    ("Westrock",                    "westrock.com"),
    ("Williams Companies",          "williams.com"),
    ("WW Grainger",                 "grainger.com"),
    ("Xcel Energy",                 "xcelenergy.com"),
    ("Xerox Holdings",              "xerox.com"),
    ("Xylem",                       "xylem.com"),
    ("Yum Brands",                  "yum.com"),
    ("Zimmer Biomet Holdings",      "zimmerbiomet.com"),
    ("Zoetis",                      "zoetis.com"),
    ("Zions Bancorporation",        "zionsbancorporation.com"),
    # Rank 251-300
    ("Affiliated Managers Group",   "amg.com"),
    ("Aflac",                       "aflac.com"),
    ("Air Products & Chemicals",    "airproducts.com"),
    ("Airbnb",                      "airbnb.com"),
    ("Alaska Air Group",            "alaskaair.com"),
    ("Alibaba Group",               "alibaba.com"),
    ("Allegion",                    "allegion.com"),
    ("Alliance Data Systems",       "alliancedata.com"),
    ("Alliant Energy",              "alliantenergy.com"),
    ("Ally Financial",              "ally.com"),
    ("Alnylam Pharmaceuticals",     "alnylam.com"),
    ("Altria Group",                "altria.com"),
    ("Amcor",                       "amcor.com"),
    ("Ameren",                      "ameren.com"),
    ("American Airlines Group",     "aa.com"),
    ("American Electric Power",     "aep.com"),
    ("American Tower",              "americantower.com"),
    ("Amphenol",                    "amphenol.com"),
    ("Analog Devices",              "analog.com"),
    ("Anthem",                      "anthem.com"),
    ("Aon",                         "aon.com"),
    ("Aptiv",                       "aptiv.com"),
    ("Applied Materials",           "appliedmaterials.com"),
    ("Assurant",                    "assurant.com"),
    ("Automatic Data Processing",   "adp.com"),
    ("AvalonBay Communities",       "avalonbay.com"),
    ("Avery Dennison",              "averydennison.com"),
    ("Avis Budget Group",           "avisbudget.com"),
    ("Axon Enterprise",             "axon.com"),
    ("Ball Corporation",            "ball.com"),
    ("Becton Dickinson",            "bd.com"),
    ("Benchmark Electronics",       "bench.com"),
    ("Bio-Techne",                  "bio-techne.com"),
    ("Black & Decker",              "blackanddecker.com"),
    ("BlackRock",                   "blackrock.com"),
    ("Block",                       "block.xyz"),
    ("BorgWarner",                  "borgwarner.com"),
    ("Bristol-Myers Squibb",        "bms.com"),
    ("Broadcom",                    "broadcom.com"),
    ("Broadridge Financial Solutions","broadridge.com"),
    ("Bunge",                       "bunge.com"),
    ("Burford Capital",             "burfordcapital.com"),
    ("CBRE Group",                  "cbre.com"),
    ("CDW",                         "cdw.com"),
    ("CF Industries Holdings",      "cfindustries.com"),
    ("Change Healthcare",           "changehealthcare.com"),
    ("Charles Schwab",              "schwab.com"),
    ("Chemours",                    "chemours.com"),
    ("Church & Dwight",             "churchdwight.com"),
    ("Cintas",                      "cintas.com"),
    # Rank 301-350
    ("Citrix Systems",              "citrix.com"),
    ("ClearPoint Neuro",            "clearpointneuro.com"),
    ("Clorox",                      "thecloroxcompany.com"),
    ("CMS Energy",                  "cmsenergy.com"),
    ("Cognizant Technology",        "cognizant.com"),
    ("Columbia Sportswear",         "columbia.com"),
    ("Comcast",                     "comcast.com"),
    ("CommScope Holding",           "commscope.com"),
    ("Conagra Brands",              "conagrabrands.com"),
    ("ConEd",                       "coned.com"),
    ("Conifer Health Solutions",    "coniferhealth.com"),
    ("Constellation Brands",        "cbrands.com"),
    ("Corning",                     "corning.com"),
    ("Corteva",                     "corteva.com"),
    ("Crane Holdings",              "craneholdings.com"),
    ("Crown Holdings",              "crowncork.com"),
    ("Curtiss-Wright",              "curtisswright.com"),
    ("Danaher",                     "danaher.com"),
    ("DaVita",                      "davita.com"),
    ("Dexcom",                      "dexcom.com"),
    ("Discovery",                   "discovery.com"),
    ("Dish Network",                "dish.com"),
    ("Dominion Energy",             "dominionenergy.com"),
    ("Dover",                       "dovercorporation.com"),
    ("Eaton",                       "eaton.com"),
    ("Ebay",                        "ebay.com"),
    ("Edwards Lifesciences",        "edwards.com"),
    ("Elastic",                     "elastic.co"),
    ("Emerson Electric",            "emerson.com"),
    ("Entergy",                     "entergy.com"),
    ("Envision Healthcare",         "envisionhealth.com"),
    ("EOG Resources",               "eogresources.com"),
    ("Equifax",                     "equifax.com"),
    ("Equinix",                     "equinix.com"),
    ("Equity Residential",          "equityresidential.com"),
    ("Expeditors International",    "expeditors.com"),
    ("Experian",                    "experian.com"),
    ("Extra Space Storage",         "extraspace.com"),
    ("F5",                          "f5.com"),
    ("Fair Isaac",                  "fico.com"),
    ("Fidelity National Information","fis.com"),
    ("Fifth Third Bancorp",         "53.com"),
    ("First Republic Bank",         "firstrepublic.com"),
    ("FleetCor Technologies",       "fleetcor.com"),
    ("Flex",                        "flex.com"),
    ("Flowserve",                   "flowserve.com"),
    ("Foot Locker",                 "footlocker.com"),
    ("FormFactor",                  "formfactor.com"),
    ("Fortune Brands Home",         "fortunebrandshome.com"),
    ("Fox Corporation",             "foxcorporation.com"),
    # Rank 351-400
    ("Freeport-McMoRan",            "fcx.com"),
    ("Gap",                         "gap.com"),
    ("Gartner",                     "gartner.com"),
    ("Generac Holdings",            "generac.com"),
    ("General Dynamics",            "gd.com"),
    ("General Mills",               "generalmills.com"),
    ("Genuine Parts",               "genuineparts.com"),
    ("Globe Life",                  "globelifeinsurance.com"),
    ("Hanesbrands",                 "hanesbrandsinc.com"),
    ("Hasbro",                      "hasbro.com"),
    ("Healtheon",                   "healtheon.com"),
    ("Henry Schein",                "henryschein.com"),
    ("Hershey",                     "hersheys.com"),
    ("Hewlett Packard Enterprise",  "hpe.com"),
    ("Hilton Worldwide Holdings",   "hilton.com"),
    ("Host Hotels & Resorts",       "hosthotels.com"),
    ("H&R Block",                   "hrblock.com"),
    ("HRL Laboratories",            "hrl.com"),
    ("Huntington Ingalls Industries","huntingtoningalls.com"),
    ("Hyatt Hotels",                "hyatt.com"),
    ("Illinois Tool Works",         "itw.com"),
    ("Illumina",                    "illumina.com"),
    ("IMS Health Holdings",         "ims.com"),
    ("Incyte",                      "incyte.com"),
    ("Insight Direct",              "insight.com"),
    ("Intel",                       "intel.com"),
    ("Intuit",                      "intuit.com"),
    ("IPG Photonics",               "ipgphotonics.com"),
    ("Iron Mountain",               "ironmountain.com"),
    ("Jack Henry & Associates",     "jackhenry.com"),
    ("Jabil",                       "jabil.com"),
    ("JB Hunt Transport Services",  "jbhunt.com"),
    ("JLL",                         "jll.com"),
    ("KB Home",                     "kbhome.com"),
    ("KLA",                         "kla.com"),
    ("Koch Industries",             "kochind.com"),
    ("Kraft Heinz",                 "kraftheinzcompany.com"),
    ("L3Harris Technologies",       "l3harris.com"),
    ("Lam Research",                "lamresearch.com"),
    ("Lamb Weston Holdings",        "lambweston.com"),
    ("Las Vegas Sands",             "sands.com"),
    ("Lear",                        "lear.com"),
    ("Liberty Media",               "libertymedia.com"),
    ("Live Nation Entertainment",   "livenationentertainment.com"),
    ("Lumen Technologies",          "lumen.com"),
    ("Lyondell Basell Industries",  "lyondellbasell.com"),
    ("ManpowerGroup",               "manpower.com"),
    ("Masco",                       "masco.com"),
    ("Maxim Integrated",            "maximintegrated.com"),
    ("MAXIMUS",                     "maximus.com"),
    # Rank 401-450
    ("Mead Johnson Nutrition",      "meadjohnson.com"),
    ("Medical Properties Trust",    "medicalpropertiestrust.com"),
    ("Medtronic",                   "medtronic.com"),
    ("Meritage Homes",              "meritagehomes.com"),
    ("Micron Technology",           "micron.com"),
    ("Mid-America Apartment Communities","maac.com"),
    ("Molson Coors Beverage",       "molsoncoors.com"),
    ("Moody's",                     "moodys.com"),
    ("Motorola Solutions",          "motorolasolutions.com"),
    ("Murphy Oil",                  "murphyoilcorp.com"),
    ("Murphy USA",                  "murphyusa.com"),
    ("National Fuel Gas",           "nationalfuelgas.com"),
    ("National Instruments",        "ni.com"),
    ("Navient",                     "navient.com"),
    ("NCR",                         "ncr.com"),
    ("Netflix",                     "netflix.com"),
    ("Newell Brands",               "newellbrands.com"),
    ("News Corp",                   "newscorp.com"),
    ("NextEra Energy",              "nexteraenergy.com"),
    ("NiSource",                    "nisource.com"),
    ("NortonLifeLock",              "nortonlifelock.com"),
    ("Novelis",                     "novelis.com"),
    ("Nutanix",                     "nutanix.com"),
    ("NVR",                         "nvrinc.com"),
    ("NXP Semiconductors",          "nxp.com"),
    ("Olin",                        "olin.com"),
    ("On Semiconductor",            "onsemi.com"),
    ("Oshkosh",                     "oshkoshcorp.com"),
    ("Pactiv Evergreen",            "pactivevergreen.com"),
    ("Packaging Corp of America",   "packagingcorp.com"),
    ("Palo Alto Networks",          "paloaltonetworks.com"),
    ("Patterson Companies",         "pattersoncompanies.com"),
    ("Paycom Software",             "paycom.com"),
    ("Paychex",                     "paychex.com"),
    ("Penske Truck Leasing",        "pensketruckleasing.com"),
    ("PerkinElmer",                 "perkinelmer.com"),
    ("PG&E",                        "pge.com"),
    ("Philip Morris International", "pmi.com"),
    ("Pinnacle West Capital",       "pinnaclewest.com"),
    ("PNC Financial Services",      "pnc.com"),
    ("Pool",                        "poolcorp.com"),
    ("Praxair",                     "praxair.com"),
    ("Prologis",                    "prologis.com"),
    ("Protective Life",             "protective.com"),
    ("Public Service Enterprise",   "pseg.com"),
    ("Public Storage",              "publicstorage.com"),
    ("Pulte Group",                 "pulte.com"),
    ("PulteGroup",                  "pultegroup.com"),
    ("QUALCOMM",                    "qualcomm.com"),
    ("Quest Diagnostics",           "questdiagnostics.com"),
    # Rank 451-500
    ("Raytheon",                    "raytheon.com"),
    ("Realty Income",               "realtyincome.com"),
    ("Reinsurance Group of America","rgare.com"),
    ("Reliance Steel & Aluminum",   "rsac.com"),
    ("Rexnord",                     "rexnord.com"),
    ("Rheem Manufacturing",         "rheem.com"),
    ("Robert Half",                 "roberthalf.com"),
    ("Rockwell Collins",            "rockwellcollins.com"),
    ("ROPER Technologies",          "ropertech.com"),
    ("Rotary",                      "rotary.org"),
    ("Ryder System",                "ryder.com"),
    ("SAIC",                        "saic.com"),
    ("Samsung Electronics America", "samsung.com"),
    ("SBA Communications",          "sbasite.com"),
    ("Seagate Technology",          "seagate.com"),
    ("SEI Investments",             "seic.com"),
    ("Sempra Energy",               "sempra.com"),
    ("Signature Aviation",          "signatureaviation.com"),
    ("SkyWest",                     "skywest.com"),
    ("Snap",                        "snap.com"),
    ("SolarEdge Technologies",      "solaredge.com"),
    ("Southwest Airlines",          "southwest.com"),
    ("Spirit Airlines",             "spirit.com"),
    ("Spotify",                     "spotify.com"),
    ("Sprouts Farmers Market",      "sprouts.com"),
    ("Spotify Technology",          "spotify.com"),
    ("SPX Technologies",            "spx.com"),
    ("Stanley Black & Decker",      "stanleyblackanddecker.com"),
    ("Stericycle",                  "stericycle.com"),
    ("Sun Life Financial",          "sunlife.com"),
    ("Suntrust Banks",              "suntrust.com"),
    ("TD Synnex",                   "synnex.com"),
    ("Tech Data",                   "techdata.com"),
    ("Telephone & Data Systems",    "teldta.com"),
    ("Teradata",                    "teradata.com"),
    ("Thor Industries",             "thorindustries.com"),
    ("TotalEnergies",               "totalenergies.com"),
    ("Tower Semiconductor",         "towersemi.com"),
    ("Tractor Supply",              "tractorsupply.com"),
    ("TransDigm Group",             "transdigm.com"),
    ("TransUnion",                  "transunion.com"),
    ("Trimble",                     "trimble.com"),
    ("Triumph Group",               "triumphgroup.com"),
    ("Twilio",                      "twilio.com"),
    ("Tyler Technologies",          "tylertech.com"),
    ("United States Steel",         "ussteel.com"),
    ("United Therapeutics",         "unither.com"),
    ("UnitedHealth",                "uhc.com"),
    ("Universal Health Services",   "uhsinc.com"),
    ("Unum Group",                  "unum.com"),
    ("V.F. Corporation",            "vfc.com"),
    ("Veeva Systems",               "veeva.com"),
    ("Vertex Pharmaceuticals",      "vrtx.com"),
    ("Visa",                        "visa.com"),
    ("Voya Financial",              "voya.com"),
    ("Wesco International",         "wesco.com"),
    ("Western Union",               "westernunion.com"),
    ("Whirlpool",                   "whirlpool.com"),
    ("World Fuel Services",         "wfscorp.com"),
    ("Wyndham Hotels & Resorts",    "wyndhamhotels.com"),
    ("Zendesk",                     "zendesk.com"),
]

# De-duplicate (keep first occurrence by name)
_seen = set()
_deduped = []
for entry in FORTUNE_500:
    key = entry[0].lower().strip()
    if key not in _seen:
        _seen.add(key)
        _deduped.append(entry)
FORTUNE_500 = _deduped


# ─── Logo Validator (lightweight — no CV required) ────────────────────────────

def _is_valid_logo_bytes(data: bytes, min_size: int = 500, min_dim: int = 32) -> tuple[bool, str]:
    """
    Quick check that downloaded bytes look like an actual logo image.
    Returns (valid, reason).
    """
    if len(data) < min_size:
        return False, f"Too small ({len(data)} bytes)"

    try:
        img = Image.open(io.BytesIO(data)).convert("RGBA")
        w, h = img.size
        if w < min_dim or h < min_dim:
            return False, f"Image too small ({w}x{h})"
        if w > 2000 or h > 2000:
            # Resize check — might be a banner photo
            ar = w / h if h else 1
            if ar > 8 or ar < 0.1:
                return False, f"Extreme aspect ratio ({ar:.2f})"
        return True, "OK"
    except Exception as e:
        return False, f"Cannot decode: {e}"


# ─── Fetch functions ──────────────────────────────────────────────────────────

def _get(url: str) -> bytes | None:
    try:
        r = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
        if r.status_code == 200 and len(r.content) > 200:
            return r.content
    except Exception:
        pass
    return None


def fetch_clearbit(domain: str) -> bytes | None:
    return _get(f"https://logo.clearbit.com/{domain}")


def fetch_clearbit_slug(name: str) -> bytes | None:
    slug = re.sub(r"[^a-z0-9]", "", name.lower())
    if slug:
        return _get(f"https://logo.clearbit.com/{slug}.com")
    return None


def fetch_wikipedia(name: str) -> bytes | None:
    try:
        encoded = requests.utils.quote(name)
        r = requests.get(
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{encoded}",
            timeout=TIMEOUT, headers=HEADERS
        )
        if r.status_code == 200:
            data = r.json()
            thumb = data.get("thumbnail", {}).get("source", "")
            if thumb:
                return _get(thumb)
    except Exception:
        pass
    return None


def fetch_duckduckgo(name: str) -> bytes | None:
    try:
        from duckduckgo_search import DDGS
        with DDGS() as ddgs:
            results = ddgs.images(f"{name} logo transparent", max_results=5)
            for res in (results or []):
                url = res.get("image", "")
                if url:
                    data = _get(url)
                    if data:
                        valid, _ = _is_valid_logo_bytes(data)
                        if valid:
                            return data
    except Exception:
        pass
    return None


# ─── Download one company ─────────────────────────────────────────────────────

def download_logo(company: str, domain: str, out_dir: str, resume: bool) -> dict:
    """
    Try all sources in order. Save the first valid logo found.
    Returns a status dict: {company, status, source, path}
    """
    safe_name = re.sub(r'[<>:"/\\|?*]', "", company)
    out_path   = os.path.join(out_dir, f"{safe_name}.png")

    if resume and os.path.exists(out_path):
        return {"company": company, "status": "skipped", "source": "cache", "path": out_path}

    sources = [
        ("Clearbit domain",  lambda: fetch_clearbit(domain)),
        ("Clearbit slug",    lambda: fetch_clearbit_slug(company)),
        ("Wikipedia",        lambda: fetch_wikipedia(company)),
        ("DuckDuckGo",       lambda: fetch_duckduckgo(company)),
    ]

    for src_name, fetcher in sources:
        time.sleep(DELAY_BETWEEN)
        data = fetcher()
        if data is None:
            continue
        valid, reason = _is_valid_logo_bytes(data)
        if not valid:
            print(f"  [!] {company} [{src_name}] -- invalid: {reason}")
            continue
        # Save as PNG
        try:
            img = Image.open(io.BytesIO(data)).convert("RGBA")
            img.save(out_path, "PNG")
            print(f"  [OK] {company} <- {src_name}")
            return {"company": company, "status": "ok", "source": src_name, "path": out_path}
        except Exception as e:
            print(f"  [FAIL] {company} -- save failed: {e}")
            continue

    print(f"  [FAIL] {company} -- all sources failed")
    return {"company": company, "status": "failed", "source": None, "path": None}


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Fortune 500 Logo Downloader")
    parser.add_argument("--out",     default=DEFAULT_OUT,      help="Output directory")
    parser.add_argument("--workers", default=DEFAULT_WORKERS,  type=int, help="Thread pool size")
    parser.add_argument("--resume",  action="store_true",      help="Skip already-downloaded logos")
    args = parser.parse_args()

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    print(f"\n=== Fortune 500 Logo Downloader ===")
    print(f"   Output : {out_dir}")
    print(f"   Workers: {args.workers}")
    print(f"   Resume : {args.resume}")
    print(f"   Total  : {len(FORTUNE_500)} companies\n")

    results  = []
    start_ts = time.time()

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(download_logo, company, domain, out_dir, args.resume): company
            for company, domain in FORTUNE_500
        }
        for fut in concurrent.futures.as_completed(futures):
            try:
                results.append(fut.result())
            except Exception as e:
                company = futures[fut]
                results.append({"company": company, "status": "error", "source": None, "path": None})
                print(f"  [ERR] {company} -- unexpected error: {e}")

    # ── Summary ───────────────────────────────────────────────────────────────
    elapsed  = time.time() - start_ts
    ok       = [r for r in results if r["status"] == "ok"]
    skipped  = [r for r in results if r["status"] == "skipped"]
    failed   = [r for r in results if r["status"] in ("failed", "error")]

    print(f"\n{'='*55}")
    print(f"[+] Downloaded : {len(ok)}")
    print(f"[>] Skipped    : {len(skipped)} (already cached)")
    print(f"[-] Failed     : {len(failed)}")
    print(f"[T] Time       : {elapsed:.1f}s")
    print(f"[D] Saved to   : {out_dir}")

    if failed:
        print("\nFailed companies:")
        for r in failed:
            print(f"  - {r['company']}")

    # Write a JSON summary
    import json
    summary_path = os.path.join(out_dir, "_download_summary.json")
    with open(summary_path, "w") as f:
        json.dump({
            "downloaded": len(ok),
            "skipped":    len(skipped),
            "failed":     len(failed),
            "elapsed_s":  round(elapsed, 1),
            "results":    results,
        }, f, indent=2)
    print(f"\n[i] Summary written -> {summary_path}\n")


if __name__ == "__main__":
    main()
