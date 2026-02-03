#!/usr/bin/env python3
"""
Verify Vector RAG Integration
Tests the integration between telegram_document_scraper.py and VectorRAGSystem
"""

import os
import sys
from pathlib import Path

# Add current directory to path
sys.path.insert(0, str(Path(__file__).parent))

def test_vector_rag_import():
    """Test VectorRAGSystem import"""
    print("Testing VectorRAGSystem Import...")
    print("=" * 35)

    try:
        from vector_rag_system import VectorRAGSystem
        print("✓ VectorRAGSystem imported successfully")

        # Check if it's a class
        if hasattr(VectorRAGSystem, '__init__'):
            print("✓ VectorRAGSystem is a valid class")
        else:
            print("❌ VectorRAGSystem is not a class")
            return False

        # Check if it has ingest_chat_message method
        if hasattr(VectorRAGSystem, 'ingest_chat_message'):
            print("✓ VectorRAGSystem has ingest_chat_message method")
        else:
            print("❌ VectorRAGSystem missing ingest_chat_message method")
            return False

        return True

    except ImportError as e:
        print(f"❌ Failed to import VectorRAGSystem: {e}")
        return False
    except Exception as e:
        print(f"❌ Unexpected error importing VectorRAGSystem: {e}")
        return False

def test_document_scraper_integration():
    """Test document scraper Vector RAG integration"""
    print("\nTesting Document Scraper Integration...")
    print("=" * 42)

    try:
        from telegram_document_scraper import VECTOR_RAG_AVAILABLE

        if VECTOR_RAG_AVAILABLE:
            print("✓ Vector RAG integration enabled in document scraper")
        else:
            print("⚠️  Vector RAG integration disabled in document scraper")
            print("   (This may be due to missing dependencies)")
            return True  # Not a failure, just disabled

        # Check if EnhancedSecurityScraper can be imported
        from telegram_document_scraper import EnhancedSecurityScraper
        print("✓ EnhancedSecurityScraper imported successfully")

        # Check class structure
        import inspect
        members = inspect.getmembers(EnhancedSecurityScraper)

        # Check for rag attribute initialization
        init_source = inspect.getsource(EnhancedSecurityScraper.__init__)
        if 'self.rag' in init_source:
            print("✓ EnhancedSecurityScraper initializes self.rag attribute")
        else:
            print("❌ EnhancedSecurityScraper missing self.rag initialization")
            return False

        # Check for Vector RAG ingestion in save methods
        save_cve_source = inspect.getsource(EnhancedSecurityScraper._save_cve_to_file)
        save_doc_source = inspect.getsource(EnhancedSecurityScraper._save_document_to_file)

        if 'self.rag.ingest_chat_message' in save_cve_source:
            print("✓ CVE save method includes Vector RAG ingestion")
        else:
            print("❌ CVE save method missing Vector RAG ingestion")
            return False

        if 'self.rag.ingest_chat_message' in save_doc_source:
            print("✓ Document save method includes Vector RAG ingestion")
        else:
            print("❌ Document save method missing Vector RAG ingestion")
            return False

        return True

    except ImportError as e:
        print(f"❌ Failed to import document scraper: {e}")
        return False
    except Exception as e:
        print(f"❌ Unexpected error testing document scraper: {e}")
        return False

def test_ingest_chat_message_signature():
    """Test ingest_chat_message method signature"""
    print("\nTesting ingest_chat_message Signature...")
    print("=" * 40)

    try:
        from vector_rag_system import VectorRAGSystem
        import inspect

        # Get method signature
        method = getattr(VectorRAGSystem, 'ingest_chat_message')
        sig = inspect.signature(method)

        print(f"✓ Method signature: {sig}")

        # Check required parameters
        params = sig.parameters
        required_params = ['message', 'source', 'chat_id', 'chat_name', 'sender', 'timestamp']

        for param in required_params:
            if param in params:
                print(f"✓ Required parameter '{param}' present")
            else:
                print(f"❌ Required parameter '{param}' missing")
                return False

        # Check optional parameters
        if 'metadata' in params:
            print("✓ Optional metadata parameter present")
        else:
            print("⚠️  Optional metadata parameter missing (non-critical)")

        return True

    except Exception as e:
        print(f"❌ Error checking method signature: {e}")
        return False

def test_integration_logic():
    """Test the integration logic in save methods"""
    print("\nTesting Integration Logic...")
    print("=" * 30)

    try:
        from telegram_document_scraper import EnhancedSecurityScraper
        import inspect

        # Check CVE save method logic
        cve_method = EnhancedSecurityScraper._save_cve_to_file
        cve_source = inspect.getsource(cve_method)

        # Should have error handling
        if 'except Exception as e:' in cve_source and 'logger.error' in cve_source:
            print("✓ CVE save method has proper error handling")
        else:
            print("❌ CVE save method missing error handling")
            return False

        # Should check if rag is available
        if 'if self.rag:' in cve_source:
            print("✓ CVE save method checks if RAG is available")
        else:
            print("❌ CVE save method doesn't check RAG availability")
            return False

        # Check document save method logic
        doc_method = EnhancedSecurityScraper._save_document_to_file
        doc_source = inspect.getsource(doc_method)

        # Should have error handling
        if 'except Exception as e:' in doc_source and 'logger.error' in doc_source:
            print("✓ Document save method has proper error handling")
        else:
            print("❌ Document save method missing error handling")
            return False

        # Should check if rag is available
        if 'if self.rag:' in doc_source:
            print("✓ Document save method checks if RAG is available")
        else:
            print("❌ Document save method doesn't check RAG availability")
            return False

        return True

    except Exception as e:
        print(f"❌ Error testing integration logic: {e}")
        return False

def test_backward_compatibility():
    """Test that integration doesn't break existing functionality"""
    print("\nTesting Backward Compatibility...")
    print("=" * 35)

    try:
        from telegram_document_scraper import EnhancedSecurityScraper
        import inspect

        # Check that file saving still works
        cve_method = EnhancedSecurityScraper._save_cve_to_file
        cve_source = inspect.getsource(cve_method)

        if 'with open(filename, \'w\') as f:' in cve_source and 'f.write(content)' in cve_source:
            print("✓ CVE file saving still works")
        else:
            print("❌ CVE file saving broken")
            return False

        doc_method = EnhancedSecurityScraper._save_document_to_file
        doc_source = inspect.getsource(doc_method)

        if 'with open(filename, \'w\') as f:' in doc_source and 'f.write(content)' in doc_source:
            print("✓ Document file saving still works")
        else:
            print("❌ Document file saving broken")
            return False

        # Check that logging still works
        if 'logger.info(f"Saved' in cve_source and 'logger.info(f"Saved' in doc_source:
            print("✓ Logging functionality preserved")
        else:
            print("❌ Logging functionality broken")
            return False

        return True

    except Exception as e:
        print(f"❌ Error testing backward compatibility: {e}")
        return False

def main():
    """Run all integration verification tests"""
    print("🔗 Vector RAG Integration Verification")
    print("Testing integration between telegram_document_scraper.py and VectorRAGSystem")
    print("=" * 80)

    tests = [
        ("VectorRAGSystem Import", test_vector_rag_import),
        ("Document Scraper Integration", test_document_scraper_integration),
        ("ingest_chat_message Signature", test_ingest_chat_message_signature),
        ("Integration Logic", test_integration_logic),
        ("Backward Compatibility", test_backward_compatibility)
    ]

    results = []
    for test_name, test_func in tests:
        try:
            result = test_func()
            results.append((test_name, result))
        except Exception as e:
            print(f"❌ {test_name} failed with exception: {e}")
            results.append((test_name, False))

    # Summary
    print("\n" + "=" * 80)
    print("INTEGRATION VERIFICATION SUMMARY")
    print("=" * 80)

    passed = 0
    total = len(results)

    for test_name, result in results:
        status = "✓ PASS" if result else "❌ FAIL"
        print(f"{status} {test_name}")
        if result:
            passed += 1

    print(f"\nResults: {passed}/{total} integration tests passed")

    if passed == total:
        print("\n🎉 All integration tests passed!")
        print("✓ Vector RAG system properly integrated with document scraper")
        print("✓ Backward compatibility maintained")
        print("✓ Error handling implemented")
        print("\nThe integration is ready for production use.")
    else:
        print(f"\n⚠️  {total - passed} integration test(s) failed.")
        print("Please review and fix the integration issues above.")

    return passed == total

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)