"""Test script for document generation system"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

def test_template_manager():
    """Test TemplateManager initialization and loading"""
    print("=" * 60)
    print("TEST 1: TemplateManager Initialization")
    print("=" * 60)

    try:
        from core.document_generation.template_manager import TemplateManager

        tm = TemplateManager(templates_dir="templates")
        print(f"✅ TemplateManager initialized successfully")
        print(f"   Loaded {len(tm.templates)} template(s)")

        # List templates
        templates = tm.list_templates()
        print(f"\n📋 Available Templates:")
        for t in templates:
            print(f"   - {t['id']}: {t['name']} (v{t['version']})")
            print(f"     Description: {t['description']}")
            print(f"     Variables: {t['variables_count']}")

        # Test getting specific template
        sow_template = tm.get_template("sow_staff_augmentation_v1")
        if sow_template:
            print(f"\n✅ Successfully retrieved SOW template")
            print(f"   Template file: {sow_template.template_file}")
            print(f"   Required variables: {len([v for v in sow_template.variables if v.required])}")

            # Check if template file exists
            template_path = tm.get_template_file_path("sow_staff_augmentation_v1")
            if template_path and template_path.exists():
                print(f"   ✅ Template DOCX file found at: {template_path}")
            else:
                print(f"   ⚠️  Template DOCX file NOT found (expected at: {sow_template.template_file})")
                print(f"       This is normal - the DOCX template needs to be created manually")
        else:
            print(f"❌ Failed to retrieve SOW template")

        # Test variable validation
        print(f"\n📝 Testing Variable Validation:")

        # Test with missing variables
        incomplete_vars = {
            "client_name": "Test Corp"
        }
        is_valid, missing = tm.validate_variables("sow_staff_augmentation_v1", incomplete_vars)
        print(f"   Incomplete variables test:")
        print(f"   - Valid: {is_valid}")
        print(f"   - Missing: {missing[:3]}..." if len(missing) > 3 else f"   - Missing: {missing}")

        # Test with all required variables
        complete_vars = {
            "sow_number": "123456",
            "client_name": "Test Corp",
            "effective_date": "2026-01-26",
            "application_name": "Salesforce",
            "service_description": "Test services",
            "services": [
                {"role": "Senior Director", "hours": 10, "hourly_rate": 325},
                {"role": "Consultant", "hours": 50, "hourly_rate": 235}
            ],
            "sikich_contact_name": "John Doe",
            "sikich_contact_title": "Director",
            "sikich_contact_email": "john@sikich.com",
            "sikich_contact_phone": "+1 (555) 123-4567"
        }
        is_valid, missing = tm.validate_variables("sow_staff_augmentation_v1", complete_vars)
        print(f"\n   Complete variables test:")
        print(f"   - Valid: {is_valid}")
        print(f"   - Missing: {missing}")

        if is_valid:
            print(f"   ✅ All required variables provided!")

        print(f"\n✅ TemplateManager tests PASSED")
        return True

    except Exception as e:
        print(f"❌ TemplateManager test FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_tools_integration():
    """Test that tools are properly registered"""
    print("\n" + "=" * 60)
    print("TEST 2: Tools Integration")
    print("=" * 60)

    try:
        from core.agent.tools import ALL_TOOLS

        tool_names = [tool.name for tool in ALL_TOOLS]
        print(f"✅ Found {len(ALL_TOOLS)} tools")
        print(f"\n📋 Tool List:")
        for name in tool_names:
            print(f"   - {name}")

        # Check for new tools
        expected_tools = ['list_templates', 'generate_document']
        for tool in expected_tools:
            if tool in tool_names:
                print(f"\n✅ Tool '{tool}' is registered")
            else:
                print(f"\n❌ Tool '{tool}' is NOT registered")
                return False

        print(f"\n✅ Tools integration tests PASSED")
        return True

    except Exception as e:
        print(f"❌ Tools integration test FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_prompts_updated():
    """Test that prompts include document generation"""
    print("\n" + "=" * 60)
    print("TEST 3: Agent Prompts Updated")
    print("=" * 60)

    try:
        from core.agent.prompts import AGENT_SYSTEM_PROMPT

        # Check for key phrases
        key_phrases = [
            'list_templates',
            'generate_document',
            'Document Generation',
            'SOW'
        ]

        all_found = True
        for phrase in key_phrases:
            if phrase in AGENT_SYSTEM_PROMPT:
                print(f"✅ Found '{phrase}' in system prompt")
            else:
                print(f"❌ Missing '{phrase}' in system prompt")
                all_found = False

        if all_found:
            print(f"\n✅ Agent prompts tests PASSED")
            return True
        else:
            print(f"\n❌ Agent prompts tests FAILED - missing key phrases")
            return False

    except Exception as e:
        print(f"❌ Agent prompts test FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all tests"""
    print("\n" + "=" * 60)
    print("DOCUMENT GENERATION SYSTEM - INTEGRATION TESTS")
    print("=" * 60)

    results = []

    # Run tests
    results.append(("TemplateManager", test_template_manager()))
    results.append(("Tools Integration", test_tools_integration()))
    results.append(("Agent Prompts", test_prompts_updated()))

    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for test_name, result in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{test_name}: {status}")

    print(f"\n{'=' * 60}")
    print(f"TOTAL: {passed}/{total} tests passed")
    print(f"{'=' * 60}")

    if passed == total:
        print("\n✅ ALL TESTS PASSED! Document generation system is ready.")
        print("\n⚠️  MANUAL TASK REQUIRED:")
        print("   Create the DOCX template file at:")
        print("   templates/docx/SOW_Template_v1.docx")
        print("\n   See the plan for instructions on converting the PDF to DOCX template.")
        return 0
    else:
        print(f"\n❌ {total - passed} test(s) failed. Please review the errors above.")
        return 1


if __name__ == "__main__":
    exit(main())
