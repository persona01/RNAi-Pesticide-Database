// 统计数据
export const stats = [
    {
        icon: 'pest_control',
        title: 'Pest Species',
        number: '76',
        description: 'Covering major agricultural pests'
    },
    {
        icon: 'science',
        title: 'RNA Pesticides',
        number: '150+',
        description: 'Effective RNAi-based pesticides'
    },
    {
        icon: 'description',
        title: 'Research Papers',
        number: '2000+',
        description: 'Related research publications'
    },
    {
        icon: 'local_florist',
        title: 'Plant Species',
        number: '40+',
        description: 'Important crop plants protected'
    }
];

// 特性对比数据
export const rnaFeatures = [
    { title: 'Highly Specific' },
    { title: 'Environmentally Friendly' },
    { title: 'Target Gene Silencing' }
];

export const chemicalFeatures = [
    { title: 'Non-specific Toxicity' },
    { title: 'Environmental Pollution' },
    { title: 'Broad Spectrum' }
];

// 应用方法数据
export const methods = [
    {
        title: 'SIGS',
        subtitle: 'Spray-Induced Gene Silencing',
        description: 'Direct spray application of dsRNA to plant leaves for pest control.',
        image: '/picture/sigs_method.png',
        buttonLabel: 'Learn SIGS',
        route: '/sigs'
    },
    {
        title: 'HIGS',
        subtitle: 'Host-Induced Gene Silencing',
        description: 'Genetic modification of host plants to produce dsRNA targeting pest genes.',
        image: '/picture/higs_method.png',
        buttonLabel: 'Learn HIGS',
        route: '/higs'
    },
    {
        title: 'VIGS',
        subtitle: 'Virus-Induced Gene Silencing',
        description: 'Using viral vectors to deliver dsRNA for pest gene silencing.',
        image: '/picture/vigs_method.png',
        buttonLabel: 'Learn VIGS',
        route: '/vigs'
    }
];

// 物种数据
export const species = [
    {
        name: 'Lepidoptera',
        count: '17 species',
        examples: 'Chilo suppressalis, Helicoverpa armigera, Spodoptera frugiperda...',
        images: [
            '/picture/Lepidoptera1.svg',
            '/picture/Lepidoptera2.svg',
            '/picture/Lepidoptera3.svg',
            '/picture/Lepidoptera4.svg'
        ],
        currentSlide: 0
    },
    {
        name: 'Coleoptera',
        count: '15 species',
        examples: 'Leptinotarsa decemlineata, Diabrotica virgifera...',
        images: [
            '/picture/Coleoptera1.svg',
            '/picture/Coleoptera2.svg',
            '/picture/Coleoptera3.svg',
            '/picture/Coleoptera4.svg'
        ],
        currentSlide: 0
    },
    {
        name: 'Hemiptera',
        count: '20 species',
        examples: 'Bemisia tabaci, Myzus persicae, Aphis gossypii...',
        images: [
            '/picture/Hemiptera1.svg',
            '/picture/Hemiptera2.svg',
            '/picture/Hemiptera3.svg',
            '/picture/Hemiptera4.svg'
        ],
        currentSlide: 0
    },
    {
        name: 'Thysanoptera',
        count: '2 species',
        examples: 'Frankliniella occidentalis, Thrips palmi...',
        images: [
            '/picture/Thysanoptera1.svg',
            '/picture/Thysanoptera2.svg',
            '/picture/Thysanoptera3.svg',
            '/picture/Thysanoptera4.svg'
        ],
        currentSlide: 0
    },
    {
        name: 'Other',
        count: '22 species',
        examples: 'Tetranychus urticae, Drosophila melanogaster...',
        images: [
            '/picture/other1.svg',
            '/picture/other2.svg',
            '/picture/other3.svg',
            '/picture/other4.svg'
        ],
        currentSlide: 0
    }
];

// 可视化数据
export const visualizations = [
    {
        title: 'Pest Distribution',
        icon: '/picture/pest_distribution.png'
    },
    {
        title: 'Research Trends',
        icon: '/picture/research_trends.png'
    },
    {
        title: 'Application Methods',
        icon: '/picture/application_methods.png'
    }
];

// 出版物数据
export const publications = [
    {
        pmid: '1',
        title: 'Advances in RNAi-based pesticides for agricultural pest control',
        abstract: 'This review summarizes recent progress in the development of RNAi-based pesticides...',
        date: '2025-01-15',
        journal: 'Nature Biotechnology',
        image: '/picture/pub1.jpg',
        link: '#'
    },
    {
        pmid: '2',
        title: 'Environmental safety assessment of RNA pesticides',
        abstract: 'Comprehensive analysis of the environmental impact and safety of RNAi-based pesticides...',
        date: '2024-11-30',
        journal: 'Environmental Science & Technology',
        image: '/picture/pub2.jpg',
        link: '#'
    },
    {
        pmid: '3',
        title: 'Delivery systems for RNAi-based pesticides',
        abstract: 'Novel delivery methods to improve the efficacy and stability of RNA pesticides...',
        date: '2024-10-22',
        journal: 'Journal of Agricultural and Food Chemistry',
        image: '/picture/pub3.jpg',
        link: '#'
    }
];

// 行业动态数据
export const industryTrends = [
    {
        id: '1',
        title: 'First RNA Pesticide Approved by EPA',
        description: 'The U.S. Environmental Protection Agency has approved the first RNA-based pesticide...',
        date: '2025-03-10',
        source: 'EPA News',
        image: '/picture/trend1.jpg',
        link: '#'
    },
    {
        id: '2',
        title: 'Major Investment in RNA Pesticide Startups',
        description: 'Several biotech companies have received significant funding for RNA pesticide development...',
        date: '2025-02-18',
        source: 'Biotech Investing',
        image: '/picture/trend2.jpg',
        link: '#'
    },
    {
        id: '3',
        title: 'International Symposium on RNA Pesticides',
        description: 'Leading researchers from around the world gathered to discuss the future of RNA pesticides...',
        date: '2025-01-25',
        source: 'Research Conference',
        image: '/picture/trend3.jpg',
        link: '#'
    }
];

// 数据库特性
export const features = [
    {
        icon: 'database',
        title: 'Comprehensive Data',
        description: 'Extensive collection of RNAi-based pesticide information covering various pest species and target genes.'
    },
    {
        icon: 'search',
        title: 'Powerful Search',
        description: 'Advanced search functionality to quickly find relevant information on RNA pesticides and research.'
    },
    {
        icon: 'bar_chart',
        title: 'Data Visualization',
        description: 'Interactive charts and visualizations to help understand trends and patterns in RNA pesticide research.'
    },
    {
        icon: 'update',
        title: 'Regular Updates',
        description: 'Continuously updated with the latest research findings and developments in RNA pesticide technology.'
    }
];

// 页脚链接
export const footerLinks = [
    { name: 'PubMed', url: 'https://pubmed.ncbi.nlm.nih.gov/' },
    { name: 'CABI', url: 'https://www.cabi.org/' },
    { name: 'Web of Science', url: 'https://www.webofscience.com/' },
    { name: 'NCBI', url: 'https://www.ncbi.nlm.nih.gov/' },
    { name: 'Agropages', url: 'https://www.agropages.com/' },
    { name: 'EPA', url: 'https://www.epa.gov/pesticides' }
];

export const tollsLinks = [
    { name: 'siDirect', url: 'http://sidirect2.rnai.jp/' },
    { name: 'dsRNAEngineer', url: 'https://dsrna-engineer.cn/' },
    { name: 'RNAi Designer', url: 'https://rnaidesigner.thermofisher.com/rnaiexpress/setOption.do?designO' },
    { name: 'DSIR', url: 'http://biodev.extra.cea.fr/DSIR/DSIR.html' },
    { name: 'dsOMG', url: 'https://dsomg.sysu.edu.cn/home' }
];

export const searchColumns = [
    { label: 'All Columns', value: 'all' },
    { label: 'Target Pest', value: 'Target Pest' },
    { label: 'Pest Order', value: 'Pest Order' },
    { label: 'Target Gene', value: 'Target Gene' },
    { label: 'Gene Type', value: 'Gene Type' },
    { label: 'PMID', value: 'PMID' },
    { label: 'Reference', value: 'Reference' }
];

// Hero区域图表数据
export const heroChartData = [
    { label: 'Target Pest', count: 76, width: '65%' },
    { label: 'Pest Order', count: 12, width: '35%' },
    { label: 'Target Gene', count: 450, width: '85%' },
    { label: 'Gene Type', count: 8, width: '25%' }
];
