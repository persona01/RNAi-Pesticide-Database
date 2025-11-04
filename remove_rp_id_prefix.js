import { readFileSync, writeFileSync } from 'fs';
import { join } from 'path';

// CSV文件路径
const csvFiles = [
  'HIGS.csv',
  'MIGS.csv',
  'SIGS.csv',
  'VIGS.csv',
  'OTHERS.csv'
];

// 处理每个CSV文件
csvFiles.forEach(filename => {
  const filePath = join('D:\\Download\\quasar-main\\quasar-main\\public\\data', filename);
  
  // 读取文件
  const data = readFileSync(filePath, 'utf8');
  const lines = data.split('\n');
  
  // 处理每一行
  const processedLines = lines.map((line, index) => {
    if (line.trim() === '') return line; // 空行直接返回
    
    const fields = line.split(',');
    
    // 第一列是ID列（索引0）
    if (fields[0] && fields[0].startsWith('RP_ID:')) {
      // 移除"RP_ID:"前缀
      fields[0] = fields[0].replace('RP_ID:', '');
    }
    
    return fields.join(',');
  });
  
  // 写入处理后的数据
  writeFileSync(filePath, processedLines.join('\n'));
  console.log(`处理完成: ${filename}`);
});

console.log('所有文件处理完成!');