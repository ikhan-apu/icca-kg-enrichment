"""diagnose_wikidata_linking.py
==================================
Quick diagnostic: tries to look up common entities ('python', 'pytorch',
'tensorflow') in Wikidata to see whether the linking failure is a network
issue, an API issue, or a code issue in experiment.py.

Usage:  python diagnose_wikidata_linking.py
"""
import requests
import time

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
TEST_QUERIES = ["python", "pytorch", "tensorflow", "scikit-learn", "django"]


def wbsearchentities(term: str) -> dict:
    """Direct call to Wikidata's wbsearchentities API."""
    r = requests.get(WIKIDATA_API, params={
        "action": "wbsearchentities",
        "search": term,
        "language": "en",
        "format": "json",
        "type": "item",
        "limit": 3,
    }, timeout=20, headers={"User-Agent": "ICCA-KG-Diagnostic/1.0"})
    r.raise_for_status()
    return r.json()


def main():
    print("Testing Wikidata API connectivity and lookup behaviour...")
    print("=" * 60)
    for term in TEST_QUERIES:
        try:
            time.sleep(0.3)
            data = wbsearchentities(term)
            hits = data.get("search", [])
            if hits:
                top = hits[0]
                print(f"  '{term}' -> {top['id']}  ({top.get('label', '?')})")
                print(f"      desc: {top.get('description', '')[:60]}")
            else:
                print(f"  '{term}' -> NO HITS")
        except Exception as e:
            print(f"  '{term}' -> ERROR: {type(e).__name__}: {e}")
    print()
    print("Now testing what experiment.py's linker would have produced...")
    print("(running its linking logic on the same terms)")
    print("-" * 60)
    try:
        import experiment
        for term in TEST_QUERIES:
            qid = experiment.link_to_wikidata(term, "python")  # try a known method
            print(f"  experiment.link_to_wikidata('{term}', 'python') -> {qid}")
    except AttributeError:
        # Maybe the linker function has a different name
        print("  (couldn't find link_to_wikidata in experiment.py)")
        print("  Inspecting experiment.py for linking-related functions:")
        import inspect
        for name, obj in inspect.getmembers(experiment, inspect.isfunction):
            if "link" in name.lower() or "wiki" in name.lower():
                print(f"    - {name}{inspect.signature(obj)}")
    except Exception as e:
        print(f"  experiment.py import error: {e}")


if __name__ == "__main__":
    main()
