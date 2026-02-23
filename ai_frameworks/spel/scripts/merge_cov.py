from lxml import etree

def merge_cobertura(files, output):
    trees = [etree.parse(f) for f in files]
    base = trees[0].getroot()
    
    total_lines = sum(int(t.getroot().get('lines-valid', 0)) for t in trees)
    covered_lines = sum(int(t.getroot().get('lines-covered', 0)) for t in trees)
    line_rate = covered_lines / total_lines if total_lines else 0
    
    base.set('lines-valid', str(total_lines))
    base.set('lines-covered', str(covered_lines))
    base.set('line-rate', f'{line_rate:.4f}')
    
    base_packages = base.find('packages')
    for tree in trees[1:]:
        for package in tree.getroot().findall('packages/package'):
            base_packages.append(package)
            
    etree.ElementTree(base).write(output, pretty_print=True, xml_declaration=True, encoding='UTF-8')
    
merge_cobertura(['build/reports/cpp_gitlab_coverage.xml', 'build/reports/python_coverage.xml'], 'build/reports/merged_coverage.xml')
            